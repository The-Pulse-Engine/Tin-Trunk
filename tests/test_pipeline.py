import sqlite3
from datetime import timedelta, timezone
from pathlib import Path

import pytest
import trunkgen

from tintrunk import pipeline
from tintrunk.errors import TinTrunkError

INDIA = timezone(timedelta(hours=5, minutes=30))


def export(tmp_path: Path, lines: list[trunkgen.Line], name: str = "x.zip") -> Path:
    path = tmp_path / name
    path.write_bytes(trunkgen.zipped(trunkgen.whatsapp("Asha", lines)))
    return path


def count(con: sqlite3.Connection, table: str = "messages") -> int:
    return int(con.execute(f"SELECT count(*) FROM {table}").fetchone()[0])


def test_second_import_adds_nothing(con: sqlite3.Connection, tmp_path: Path) -> None:
    path = export(tmp_path, trunkgen.CHAT)
    assert pipeline.add(con, path).added == len(trunkgen.CHAT)
    # Another time zone must not make new messages.
    assert pipeline.add(con, path, INDIA).added == 0


def test_newer_export_adds_only_new_messages(con: sqlite3.Connection, tmp_path: Path) -> None:
    pipeline.add(con, export(tmp_path, trunkgen.CHAT[:4]))
    summary = pipeline.add(con, export(tmp_path, trunkgen.CHAT))
    assert (summary.read, summary.added) == (7, 3)


def test_same_text_in_one_minute(con: sqlite3.Connection, tmp_path: Path) -> None:
    ok = (trunkgen.START, "Asha", "ok")
    other = (trunkgen.START + timedelta(minutes=1), "Ravi", "yes")
    path = export(tmp_path, [ok, other, ok])  # a late message is not next to the first one
    assert pipeline.add(con, path).added == 3
    assert pipeline.add(con, path).added == 0


def test_time_zone(con: sqlite3.Connection, tmp_path: Path) -> None:
    pipeline.add(con, export(tmp_path, trunkgen.CHAT[:1]), INDIA)
    sent = con.execute("SELECT sent_at FROM messages").fetchone()[0]
    assert sent == (trunkgen.START - timedelta(hours=5, minutes=30)).timestamp() * 1000


def test_error_leaves_no_half_import(con: sqlite3.Connection, tmp_path: Path) -> None:
    path = tmp_path / "WhatsApp Chat with A.txt"
    good = "".join(map(trunkgen.whatsapp_line, trunkgen.CHAT))
    path.write_text(good + "14/13/25, 9:05 pm - Asha: SECRET\n", encoding="utf-8")
    with pytest.raises(TinTrunkError, match=r"line 9: ") as error:
        pipeline.add(con, path)
    assert "SECRET" not in str(error.value)
    assert [count(con, t) for t in ("messages", "imports", "chats", "people")] == [0, 0, 0, 0]


def test_unknown_export(con: sqlite3.Connection, tmp_path: Path) -> None:
    (tmp_path / "x.zip").write_bytes(trunkgen.zipped({"a.txt": b"hello"}))
    with pytest.raises(TinTrunkError, match="no importer knows"):
        pipeline.add(con, tmp_path / "x.zip")


def test_damaged_zip_central_directory(con: sqlite3.Connection, tmp_path: Path) -> None:
    path = export(tmp_path, trunkgen.CHAT)

    data = bytearray(path.read_bytes())
    central = data.rfind(b"PK\x01\x02")
    assert central != -1

    data[central] ^= 0xFF
    path.write_bytes(data)

    with pytest.raises(TinTrunkError, match="ZIP file is damaged"):
        pipeline.add(con, path)
