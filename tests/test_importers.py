"""One test for each importer: the fake chat goes in, and the same messages come out."""

import json
import socket
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
import trunkgen

from tintrunk import pipeline
from tintrunk.errors import TinTrunkError
from tintrunk.export import Export
from tintrunk.importers import IMPORTERS, Message, sms, telegram


def read(tmp_path: Path, name: str, files: dict[str, bytes]) -> tuple[str, list[Message]]:
    path = tmp_path / name
    path.write_bytes(trunkgen.zipped(files))
    with Export(path) as export:
        found = [i for i in IMPORTERS if i.detect(export)]
        assert len(found) == 1, "exactly one importer must know the export"
        return found[0].name, list(found[0].read(export))


def texts(messages: list[Message]) -> list[tuple[str, str]]:
    return [(m.sender, m.body) for m in messages]


EXPECTED = [(sender, text) for _, sender, text in trunkgen.CHAT]


def test_whatsapp_android(tmp_path: Path) -> None:
    name, got = read(tmp_path, "x.zip", trunkgen.whatsapp("Asha", trunkgen.CHAT))
    assert (name, got[0].chat, texts(got)) == ("whatsapp", "Asha", EXPECTED)
    assert got[0].sent_at == trunkgen.START.replace(tzinfo=None)


def test_whatsapp_iphone(tmp_path: Path) -> None:
    files = trunkgen.whatsapp_iphone(trunkgen.CHAT)
    name, got = read(tmp_path, "WhatsApp Chat - Family (1).zip", files)
    assert (name, got[0].chat, texts(got)) == ("whatsapp", "Family", EXPECTED)


def test_whatsapp_attachment(tmp_path: Path) -> None:
    lines = [(trunkgen.START, "Asha", "IMG-1.jpg (file attached)")]
    assert read(tmp_path, "x.zip", trunkgen.whatsapp("A", lines))[1][0].attachment == "IMG-1.jpg"


@pytest.mark.parametrize("line", ["14.03.25, 21:05 - Asha: SECRET", "03/14/25, 21:05 - A: SECRET"])
def test_whatsapp_unknown_date(tmp_path: Path, line: str) -> None:
    with pytest.raises(TinTrunkError, match="line 1: ") as error:
        read(tmp_path, "x.zip", {"WhatsApp Chat with A.txt": line.encode()})
    assert "SECRET" not in str(error.value)


def test_instagram(tmp_path: Path) -> None:
    name, got = read(tmp_path, "x.zip", trunkgen.instagram("Asha 🌻", trunkgen.CHAT))
    assert (name, got[0].chat, texts(got[::-1])) == ("instagram", "Asha 🌻", EXPECTED)
    assert got[-1].sent_at == trunkgen.START.astimezone(UTC)


@pytest.mark.parametrize("chunk", [1, telegram.CHUNK])  # 1 cuts the file at each character
def test_telegram(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, chunk: int) -> None:
    monkeypatch.setattr(telegram, "CHUNK", chunk)
    one = trunkgen.telegram_chat("Asha", trunkgen.CHAT)
    name, got = read(tmp_path, "x.zip", trunkgen.telegram(one))
    assert (name, got[0].chat, texts(got)) == ("telegram", "Asha", EXPECTED)
    assert (got[0].sent_at, got[0].source_id) == (trunkgen.START, "42/2")
    two = trunkgen.telegram_chat("Family", trunkgen.CHAT, 43)
    left = trunkgen.telegram_chat("Old group", trunkgen.CHAT, 44)
    _, got = read(tmp_path, "all.zip", trunkgen.telegram(one, two, left))
    assert texts(got) == EXPECTED * 3
    assert list(dict.fromkeys(m.chat for m in got)) == ["Asha", "Family", "Old group"]
    assert len({m.source_id for m in got}) == len(got)


def test_telegram_folder_and_file(tmp_path: Path, con: sqlite3.Connection) -> None:
    chat = trunkgen.telegram_chat("Asha", trunkgen.CHAT)
    folder = tmp_path / "ChatExport_2025-03-14"
    (folder / "files").mkdir(parents=True)
    (folder / "result.json").write_bytes(trunkgen.telegram(chat)["result.json"])
    # Files that somebody sent in the chat do not count as an export.
    (folder / "files" / "result.json").write_text("{}")
    (folder / "files" / "WhatsApp Chat with A.txt").write_text("hello")
    first = pipeline.add(con, folder)
    assert (first.app, first.added) == ("telegram", len(EXPECTED))
    assert first.skipped == {"service messages": 1}
    assert pipeline.add(con, folder / "result.json").added == 0


def test_telegram_fields(tmp_path: Path) -> None:
    base = {"type": "message", "date": "2025-03-14T21:05:00", "from": "Ravi", "from_id": "user8"}
    parts = ["see ", {"type": "link", "text": "https://example.com"}, {"type": "bold", "text": "!"}]
    chat = {
        "type": "saved_messages",
        "id": 7,
        "messages": [
            {**base, "id": 1, "text": parts},
            {**base, "id": 2, "text": "yes", "from": None, "reply_to_message_id": 1},
            {**base, "id": 3, "text": "no", "reply_to_message_id": 1, "reply_to_peer_id": "user9"},
            {**base, "id": 4, "text": "", "photo": "photos/a.jpg"},
            {**base, "id": 5, "text": "", "file": "(File not included. Change settings.)"},
            {"id": 6, "type": "unsupported"},
        ],
    }
    path = tmp_path / "x.zip"
    files = {"Export/result.json": json.dumps(chat).encode(), "Export/photos/a.jpg": b"x"}
    path.write_bytes(trunkgen.zipped(files))
    with Export(path) as export:
        got = list(telegram.Telegram().read(export))
        assert export.skipped == {"messages without text": 2}
    assert [m.body for m in got] == ["see https://example.com!", "yes", "no", ""]
    assert {m.chat for m in got} == {"Saved Messages"}
    assert got[0].sent_at == datetime(2025, 3, 14, 21, 5)  # an old export has no time zone
    assert got[1].sender == "user8"
    assert [m.reply_to for m in got] == [None, "7/1", None, None]
    assert got[3].attachment == "Export/photos/a.jpg"
    chat = {"name": None, **chat, "type": "personal_chat"}
    assert read(tmp_path, "x.zip", {"result.json": json.dumps(chat).encode()})[1][0].chat == "7"


def test_telegram_broken_file(
    tmp_path: Path, con: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [(trunkgen.START, "Asha", "SECRET " * 50)] * 3
    data = trunkgen.telegram(trunkgen.telegram_chat("Asha", lines))["result.json"]
    path = tmp_path / "result.json"
    path.write_bytes(data[:-200])  # the file is not complete
    with pytest.raises(TinTrunkError, match=r"result\.json: ") as error:
        pipeline.add(con, path)
    assert "SECRET" not in str(error.value)
    assert con.execute("SELECT count(*) FROM messages").fetchone()[0] == 0
    path.write_bytes(data)
    monkeypatch.setattr(telegram, "CHUNK", 64)
    monkeypatch.setattr(telegram, "MAX_VALUE", 300)  # one message is too large
    with pytest.raises(TinTrunkError):
        pipeline.add(con, path)


def test_other_result_json_is_not_telegram(tmp_path: Path) -> None:
    files = trunkgen.whatsapp("Asha", trunkgen.CHAT) | {"result.json": b'{"name": "x", "score": 1}'}
    assert read(tmp_path, "x.zip", files)[0] == "whatsapp"


def test_google_chat(tmp_path: Path) -> None:
    name, got = read(tmp_path, "takeout.zip", trunkgen.google_chat("Ravi", trunkgen.CHAT))
    assert (name, got[0].chat, texts(got)) == ("google_chat", "Ravi", EXPECTED)
    assert got[0].sent_at == trunkgen.START.replace(tzinfo=UTC)


def test_google_chat_space_and_attachments(tmp_path: Path) -> None:
    folder = "Takeout/Google Chat/Groups/Space samplespace"
    info = {"name": "Weekend Plan", "members": [{"name": "Asha"}, {"name": "Meera"}]}
    messages = {
        "messages": [
            {
                "creator": {"name": "Meera", "email": "meera@example.com"},
                "created_date": "Thursday, 13 June 2024 at 14:05:00 UTC",
                "attached_files": [{"export_name": "File sample.png"}],
                "message_id": "one",
            },
            {
                "creator": {"name": "Asha", "email": "asha@example.com"},
                "created_date": "Thursday, June 13, 2024 at 2:06:00\u202fPM UTC",
                "text": "yeh wala theek hai",
                "attached_files": [{"export_name": "File sample.png"}],
                "message_id": "two",
            },
        ]
    }
    other = {"messages": [{"creator": {"name": "Nobody"}, "text": "not chat"}]}
    files = {
        f"{folder}/group_info.json": json.dumps(info).encode(),
        f"{folder}/messages.json": json.dumps(messages).encode(),
        f"{folder}/File sample.png": b"not really a png",
        "Takeout/Other/messages.json": json.dumps(other).encode(),
    }
    name, got = read(tmp_path, "takeout.zip", files)
    assert name == "google_chat"
    assert [(m.chat, m.sender, m.body) for m in got] == [
        ("Weekend Plan", "Meera", "[attachment] File sample.png"),
        ("Weekend Plan", "Asha", "yeh wala theek hai"),
    ]
    assert got[0].sent_at == datetime(2024, 6, 13, 14, 5, tzinfo=UTC)
    assert [m.attachment for m in got] == [f"{folder}/File sample.png"] * 2


def test_google_chat_without_group_info(tmp_path: Path) -> None:
    folder = "Takeout/Google Chat/Groups/DM sampledm"
    messages = {
        "messages": [
            {
                "creator": {"name": "Asha"},
                "created_date": "Thursday, June 13, 2024 at 2:05:00 PM UTC",
                "text": "namaste",
                "message_id": "one",
            }
        ]
    }
    files = {f"{folder}/messages.json": json.dumps(messages).encode()}
    name, got = read(tmp_path, "takeout.zip", files)
    assert (name, [(m.chat, m.sender, m.body) for m in got]) == (
        "google_chat",
        [("Google Chat", "Asha", "namaste")],
    )


def test_google_chat_unknown_date(tmp_path: Path) -> None:
    folder = "Takeout/Google Chat/Groups/DM sampledm"
    messages = {
        "messages": [{"creator": {"name": "Asha"}, "created_date": "not a date", "text": "SECRET"}]
    }
    files = {f"{folder}/messages.json": json.dumps(messages).encode()}
    with pytest.raises(TinTrunkError, match="message 1") as error:
        read(tmp_path, "takeout.zip", files)
    assert f"{folder}/messages.json" in str(error.value)
    assert "SECRET" not in str(error.value)


def test_google_chat_wins_over_mail_in_one_archive(con: sqlite3.Connection, tmp_path: Path) -> None:
    mail = {"Takeout/Mail/All mail.mbox": trunkgen.mbox("Family", trunkgen.CHAT)["mail.mbox"]}
    path = tmp_path / "takeout.zip"
    path.write_bytes(trunkgen.zipped(trunkgen.google_chat("Ravi", trunkgen.CHAT) | mail))
    assert pipeline.add(con, path).app == "google_chat"


def test_google_chat_second_import_adds_nothing(con: sqlite3.Connection, tmp_path: Path) -> None:
    path = tmp_path / "takeout.zip"
    path.write_bytes(trunkgen.zipped(trunkgen.google_chat("Ravi", trunkgen.CHAT)))
    assert pipeline.add(con, path).added == len(trunkgen.CHAT)
    assert pipeline.add(con, path).added == 0


@pytest.mark.parametrize("chunk", [1, sms.CHUNK])  # 1 cuts the file at each byte
def test_sms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, chunk: int) -> None:
    monkeypatch.setattr(sms, "CHUNK", chunk)
    lines = [*trunkgen.CHAT, (trunkgen.START, "Ravi", 'ok 😀😀 & "bye"')]
    name, got = read(tmp_path, "x.zip", trunkgen.sms("Ravi 🌻", lines))
    assert (name, {m.chat for m in got}) == ("sms", {"Ravi 🌻"})
    owner = {"Asha": "Me", "Ravi": "Ravi 🌻"}
    assert texts(got) == [(owner[who], text) for _, who, text in lines]
    assert got[0].sent_at == trunkgen.START


@pytest.mark.parametrize("chunk", [1, sms.CHUNK])
def test_sms_unusual_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, chunk: int) -> None:
    monkeypatch.setattr(sms, "CHUNK", chunk)
    rows = (
        '<sms address="AX-BANK" date="1000" type="1" body="a&#55357;b&#0;c"'
        ' contact_name="(Unknown)"/>'
        '<sms address="AX-BANK" date="2000" type="1" body="no name"/>'
        '<sms address="AX-BANK" date="3000" type="3" body="a draft"/>'
        '<sms address="AX-BANK" date="4000" type="5" body="not sent"/>'
        '<sms address="AX-BANK" date="5000" type="1" body=""/>'
        '<mms address="1~2" date="6000"><parts><part text="x"/></parts><addrs/></mms>'
    )
    path = tmp_path / "sms.xml"
    path.write_text(f"<smses>{rows}</smses>", encoding="utf-8")
    with Export(path) as export:
        got = list(sms.Sms().read(export))
        assert texts(got) == [("AX-BANK", "a\ufffdb\ufffdc"), ("AX-BANK", "no name")]
        assert export.skipped == {
            "drafts and unsent messages": 2,
            "messages without text": 1,
            "MMS messages": 1,
        }


def test_sms_bad_files(
    tmp_path: Path, con: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = trunkgen.sms("Ravi", trunkgen.CHAT)["sms-20250314210500.xml"]
    path = tmp_path / "sms.xml"
    path.write_bytes(good[:-20])
    with pytest.raises(TinTrunkError, match="not complete"):
        pipeline.add(con, path)
    path.write_bytes(good)
    assert (pipeline.add(con, path).added, pipeline.add(con, path).added) == (len(trunkgen.CHAT), 0)
    monkeypatch.setattr(sms, "CHUNK", 16)
    monkeypatch.setattr(sms, "MAX_ITEM", 64)
    with pytest.raises(TinTrunkError, match="too large"):
        pipeline.add(con, path)


def test_mbox_standalone_and_second_import(tmp_path: Path, con: sqlite3.Connection) -> None:
    path = tmp_path / "mail.mbox"
    path.write_bytes(trunkgen.mbox("Family", trunkgen.CHAT)["mail.mbox"])
    with Export(path) as export:
        found = [i for i in IMPORTERS if i.detect(export)]
        assert [i.name for i in found] == ["email"]
        got = list(found[0].read(export))
    assert len({m.chat for m in got}) == 1
    assert got[0].chat.startswith("Family")
    assert got[0].sent_at == trunkgen.START
    assert got[1].reply_to == got[0].source_id
    assert [(m.sender, m.body.split("\n\n", 1)[1]) for m in got] == EXPECTED
    assert pipeline.add(con, path).added == len(trunkgen.CHAT)
    assert pipeline.add(con, path).added == 0


def test_mbox_threads_with_replies_before_parents(tmp_path: Path) -> None:
    root = trunkgen.email_message(trunkgen.CHAT[0], "Family", "<a@example.invalid>")
    reply = trunkgen.email_message(trunkgen.CHAT[1], "Re: Family", "<b@example.invalid>")
    reply["In-Reply-To"] = "<a@example.invalid>"
    leaf = trunkgen.email_message(trunkgen.CHAT[2], "Changed subject", "<c@example.invalid>")
    leaf["In-Reply-To"] = "<b@example.invalid>"
    other = trunkgen.email_message(trunkgen.CHAT[0], "Family", "<other@example.invalid>")
    files = {"mail.mbox": b"".join(map(trunkgen.mbox_record, [leaf, reply, root, other]))}
    name, messages = read(tmp_path, "x.zip", files)
    assert name == "email"
    assert messages[0].chat == messages[1].chat == messages[2].chat
    assert messages[0].chat.startswith("Family")
    assert messages[3].chat != messages[0].chat
    assert messages[0].reply_to == messages[1].source_id


def test_mbox_html_mime_and_quotes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_: object, **__: object) -> None:
        raise AssertionError("the email importer opened a connection")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    mail = trunkgen.email_message(trunkgen.CHAT[0], "HTML", "<html@example.invalid>")
    mail.set_content(
        '<p>New <a href="https://example.invalid">text</a>.</p>'
        '<img src="https://example.invalid/img"><script>SECRET</script>'
        '<blockquote>Old text</blockquote><div class="gmail_quote"><div>Old reply</div></div>'
        "<p>Keep this &amp; that.</p>",
        subtype="html",
    )
    mail.add_attachment("SECRET attachment", subtype="plain", filename="attached.txt")
    _, got = read(tmp_path, "html.zip", {"mail.mbox": trunkgen.mbox_record(mail)})
    assert got[0].body == "HTML\n\nNew text.\nKeep this & that."

    plain = trunkgen.email_message(trunkgen.CHAT[0], "Plain", "<plain@example.invalid>")
    plain.set_content("New text.\nOn Friday Asha wrote:\n> Old text\n> Old text 2\nFrom here.\n")
    plain.add_alternative("<p>Duplicate HTML body</p>", subtype="html")
    _, got = read(tmp_path, "plain.zip", {"mail.mbox": trunkgen.mbox_record(plain)})
    assert got[0].body == "Plain\n\nNew text.\nFrom here."


def test_mbox_unknown_and_wrong_encodings(tmp_path: Path) -> None:
    mail = trunkgen.email_message(trunkgen.CHAT[0], "Café", "<bad@example.invalid>")
    mail.set_content("café", charset="utf-8", cte="base64")
    data = trunkgen.mbox_record(mail)
    files = {"mail.mbox": data.replace(b'charset="utf-8"', b'charset="unknown-charset"')}
    _, got = read(tmp_path, "unknown.zip", files)
    assert got[0].body == "Café\n\ncafé"
    bad = data.replace(b'charset="utf-8"', b'charset="ascii"')
    _, got = read(tmp_path, "wrong.zip", {"mail.mbox": bad})
    assert got[0].body == "Café\n\ncafé"


def test_mbox_does_not_keep_oversized_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tintrunk.importers import mbox

    monkeypatch.setattr(mbox, "MAX_MESSAGE", 4096)
    big = trunkgen.email_message(
        (trunkgen.START, "Asha", "x" * 10000), "Big", "<big@example.invalid>"
    )
    small = trunkgen.email_message(trunkgen.CHAT[0], "Small", "<small@example.invalid>")
    path = tmp_path / "mail.mbox"
    path.write_bytes(trunkgen.mbox_record(big) + trunkgen.mbox_record(small))
    with Export(path) as export:
        got = list(mbox.Mbox().read(export))
        assert export.skipped["oversized emails"] == 1
        assert len(got) == 1
        assert got[0].body.startswith("Small")


def test_mbox_folder_missing_id_date_and_from_escape(
    tmp_path: Path, con: sqlite3.Connection
) -> None:
    mail = trunkgen.email_message(
        (trunkgen.START, "Asha", "From is part of the message.\nAnother line."),
        "Subject",
        "<unused@example.invalid>",
    )
    del mail["Message-ID"]
    del mail["Date"]
    path = tmp_path / "folder"
    path.mkdir()
    (path / "MAIL.MBOX").write_bytes(trunkgen.mbox_record(mail))
    (path / "irrelevant.txt").write_text("Not a mailbox", encoding="utf-8")
    with Export(path) as export:
        from tintrunk.importers.mbox import Mbox

        messages = list(Mbox().read(export))
    assert len(messages) == 1
    assert messages[0].source_id is None
    assert messages[0].sent_at == trunkgen.START.replace(tzinfo=None)
    assert messages[0].body == "Subject\n\nFrom is part of the message.\nAnother line."
    assert pipeline.add(con, path).added == 1
    assert pipeline.add(con, path).added == 0


def test_mbox_bad_envelope_does_not_report_private_content(
    tmp_path: Path, con: sqlite3.Connection
) -> None:
    path = tmp_path / "mail.mbox"
    path.write_bytes(b"SECRET\n")
    with pytest.raises(TinTrunkError, match="mail.mbox:") as error:
        pipeline.add(con, path)
    assert "SECRET" not in str(error.value)


def test_mbox_malformed_messages_do_not_abort_import(
    tmp_path: Path, con: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    from email.parser import BytesParser

    from tintrunk.importers.mbox import Mbox

    def record(
        sender: bytes,
        message_id: bytes,
        *,
        date: bytes = b"Fri, 14 Mar 2025 21:09:00 +0000",
        charset: bytes = b"utf-8",
        body: bytes = b"Text",
    ) -> bytes:
        return (
            b"From sender@example.invalid Fri Mar 14 21:09:00 2025\n"
            b"From: "
            + sender
            + b"\nMessage-ID: "
            + message_id
            + b"\nDate: "
            + date
            + b"\nSubject: Sample\n"
            b'Content-Type: text/plain; charset="' + charset + b'"\n\n' + body + b"\n\n"
        )

    records = [
        record(b"Jos\xe9 <j@x.invalid>", b"<latin@x.invalid>"),
        record("हिंदी <h@x.invalid>".encode(), b"<hindi@x.invalid>"),
        record(b"=?utf-8?B?6Q==?= <a@x.invalid>", b"<encoded@x.invalid>"),
        record(b"Asha <a@x.invalid>", b"<[abc.def@x.y-z]>"),
        record(
            b"Asha <a@x.invalid>", b"<nul@x.invalid>", charset=b"utf-8\x00", body="café".encode()
        ),
        record(b"Asha <a@x.invalid>", b"<old@x.invalid>", date=b"Wed, 01 Jan 1969 00:00:00 -0000"),
        record(b"Asha <a@x.invalid>", b"<broken@x.invalid>", body=b"forced parser failure"),
        record(
            b"Asha <a@x.invalid>",
            b"<forward@x.invalid>",
            body=b"Cover note\n---------- Forwarded message ---------\nKeep this text\n"
            b"-----Original Message-----\nDrop this quote",
        ),
        record(b"Asha <a@x.invalid>", b"<good@x.invalid>", body=b"Last good email"),
    ]
    original = BytesParser.parsebytes

    def parse(self: BytesParser, raw: bytes, headersonly: bool = False):  # type: ignore[no-untyped-def]
        if b"forced parser failure" in raw:
            raise RuntimeError("invented parsing error")
        return original(self, raw, headersonly=headersonly)

    monkeypatch.setattr(BytesParser, "parsebytes", parse)
    path = tmp_path / "mail.mbox"
    path.write_bytes(b"".join(records))
    with Export(path) as export:
        got = list(Mbox().read(export))
        assert export.skipped["malformed emails"] == 1
    assert len(got) == 8
    assert [m.sender for m in got[:3]] == ["José", "हिंदी", "é"]
    assert got[3].source_id == "<[abc.def@x.y-z]>"
    assert got[4].body.endswith("café")
    assert got[5].sent_at.isoformat() == "1969-01-01T00:00:00+00:00"
    assert got[6].body.endswith(
        "Cover note\n---------- Forwarded message ---------\nKeep this text"
    )
    assert got[7].body.endswith("Last good email")
    summary = pipeline.add(con, path)
    assert summary.added == 8
    assert summary.skipped["malformed emails"] == 1
