"""trunkgen makes fake chat exports. Tests and benchmarks use it, so no real chat is needed.

    python tools/trunkgen.py samples

Each app has one function that takes invented messages and returns the files of an export.
"""

import hashlib
import io
import json
import random
import re
import sys
import zipfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import format_datetime
from pathlib import Path

Line = tuple[datetime, str, str]  # time, sender, text

START = datetime(2025, 3, 14, 21, 5, tzinfo=UTC)
CHAT: list[Line] = [
    (START + timedelta(minutes=i), sender, text)
    for i, (sender, text) in enumerate(
        [
            ("Asha", "kal milte hain?"),
            ("Ravi", "haan, kal milthe hai"),
            ("Asha", "कल मिलते हैं"),
            ("Ravi", "ಬೇಕು ಅಂದ್ರೆ ಹೇಳು"),
            ("Asha", "The rent is due on Friday.\nPlease pay it before noon."),
            ("Ravi", "ok"),
            ("Asha", "<img src=x onerror=alert(1)> is not a picture"),
        ]
    )
]


def zipped(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.comment = b"trunkgen"
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def whatsapp_line(line: Line) -> str:
    when, sender, text = line
    return f"{when:%d/%m/%y}, {when.hour % 12 or 12}:{when:%M} {when:%p} - {sender}: {text}\n"


def whatsapp(chat: str, lines: list[Line]) -> dict[str, bytes]:
    """An Android export."""
    head = f"{START:%d/%m/%y}, 9:00 pm - Messages are end-to-end encrypted. (trunkgen)\n"
    text = head + "".join(map(whatsapp_line, lines))
    return {f"WhatsApp Chat with {chat}.txt": text.encode()}


def whatsapp_iphone(lines: list[Line]) -> dict[str, bytes]:
    """An iPhone export. The ZIP file has the name of the chat."""
    text = "".join(
        f"[{w:%d/%m/%y}, {w.hour % 12 or 12}:{w:%M:%S}\u202f{w:%p}] {s}: {t}\r\n"
        for w, s, t in lines
    )
    return {"_chat.txt": text.encode()}


def broken(text: str) -> str:
    """Instagram writes each byte of the UTF-8 text as its own character."""
    return text.encode().decode("latin-1")


def instagram(chat: str, lines: list[Line]) -> dict[str, bytes]:
    messages = [
        {"sender_name": broken(s), "timestamp_ms": int(w.timestamp() * 1000), "content": broken(t)}
        for w, s, t in reversed(lines)  # the newest message is first
    ]
    data = {"participants": [], "messages": messages, "title": broken(chat)}
    name = "your_instagram_activity/messages/inbox/chat_123/message_1.json"
    return {name: json.dumps(data).encode()}


def email_message(
    line: Line, subject: str, message_id: str, references: tuple[str, ...] = ()
) -> EmailMessage:
    """An invented email, suitable for an mbox record."""
    when, sender, body = line
    mail = EmailMessage()
    mail["From"] = f"{sender} <{sender.lower().replace(' ', '.')}@example.invalid>"
    mail["Date"] = format_datetime(when)
    mail["Subject"] = subject
    mail["Message-ID"] = message_id
    mail["X-Trunkgen"] = "trunkgen"
    if references:
        mail["References"] = " ".join(references)
        mail["In-Reply-To"] = references[-1]
    mail.set_content(body)
    return mail


def mbox_record(mail: EmailMessage) -> bytes:
    """Render an mboxrd record, including escaping body lines starting with From."""
    data = mail.as_bytes(policy=SMTP.clone(linesep="\n"))
    data = re.sub(rb"(?m)^(>*From )", rb">\1", data)
    return b"From synthetic@example.invalid Fri Mar 14 21:05:00 2025\n" + data + b"\n"


def mbox(chat: str, lines: list[Line]) -> dict[str, bytes]:
    records: list[bytes] = []
    chat_id = hashlib.sha256(chat.encode()).hexdigest()[:16]
    root = f"<{chat_id}-0@example.invalid>"
    for i, line in enumerate(lines):
        message_id = f"<{chat_id}-{i}@example.invalid>"
        mail = email_message(line, "Re: " + chat if i else chat, message_id, (root,) if i else ())
        records.append(mbox_record(mail))
    return {"mail.mbox": b"".join(records)}


SYLLABLES = (
    "ka kha ga cha ja ta da na pa ba ma ya ra la va sha sa ha ki ku ke ko mi mu me mo ni".split()
)


def many(count: int, seed: int = 1) -> Iterator[Line]:
    """Many random messages of 8 words. A few words are very common, as in a real chat."""
    rng = random.Random(seed)
    vocabulary = ["".join(rng.choices(SYLLABLES, k=rng.randint(1, 4))) for _ in range(40_000)]
    weights, total = [], 0.0
    for i in range(len(vocabulary)):
        total += 1 / (i + 1)
        weights.append(total)
    for i in range(count):
        text = " ".join(rng.choices(vocabulary, cum_weights=weights, k=8))
        yield START + timedelta(minutes=i), f"Person {i % 60}", text


def main() -> None:
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "samples")
    folder.mkdir(parents=True, exist_ok=True)
    samples = {
        "WhatsApp Chat with Asha.zip": whatsapp("Asha", CHAT),
        "WhatsApp Chat - Family.zip": whatsapp_iphone(CHAT),
        "instagram.zip": instagram("Asha 🌻", CHAT),
    }
    for name, files in samples.items():
        (folder / name).write_bytes(zipped(files))
    (folder / "mail.mbox").write_bytes(mbox("Family", CHAT)["mail.mbox"])
    print(f"wrote {len(samples) + 1} fake exports to {folder}")


if __name__ == "__main__":
    main()
