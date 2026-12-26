"""Email in the standard mbox format (tested with generated mboxrd records).

Only local files are read. MIME attachments and HTML resources are not imported.
"""

import hashlib
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime
from email import policy
from email.headerregistry import AddressHeader
from email.message import EmailMessage, MIMEPart
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import IO

from tintrunk.export import Export
from tintrunk.importers.base import Message

# The mailbox may be huge; bound both the bytes and line count of each MIME record.
MAX_MESSAGE = 16 << 20
MAX_LINES = 300_000
READ_CHUNK = 64 << 10
MESSAGE_IDS = re.compile(r"<[^<>\s]+>")
REPLY_PREFIX = re.compile(r"^(?:(?:re|fw|fwd):\s*)+", re.IGNORECASE)
QUOTE_INTRO = re.compile(r"^On .+ wrote:\s*$", re.IGNORECASE)
ORIGINAL = re.compile(r"^-{2,}\s*(?:Original Message|Forwarded message)\s*-{2,}$", re.I)
VOID_TAGS = frozenset(
    "area base br col embed hr img input link meta param source track wbr".split()
)
BLOCK_TAGS = frozenset("address article br div h1 h2 h3 h4 h5 h6 hr li p pre section tr".split())


class _TextHTML(HTMLParser):
    """Take visible text only, leaving out quoted replies and non-text content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = (dict(attrs).get("class") or "").split()
        ignore = tag in {"blockquote", "script", "style", "head", "template"} or bool(
            {"gmail_quote", "gmail_attr", "yahoo_quoted", "moz-cite-prefix"}.intersection(classes)
        )
        if self.ignored or ignore:
            if tag not in VOID_TAGS:
                self.ignored.append(tag)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self.ignored:
            if tag in self.ignored:
                # A nested block can have omitted closing tags.
                last = len(self.ignored) - 1 - self.ignored[::-1].index(tag)
                del self.ignored[last:]
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.ignored:
            self.parts.append(re.sub(r"\s+", " ", data))

    def text(self) -> str:
        return "\n".join(line.strip() for line in "".join(self.parts).splitlines() if line.strip())


def _records(file: IO[bytes], export: Export) -> Iterator[tuple[bytes, bytes]]:
    """Split at mbox envelope lines without reading the whole mailbox or a huge line."""
    record = bytearray()
    envelope: bytes | None = None
    at_start = True
    oversized = False
    lines = 0
    while chunk := file.readline(READ_CHUNK):
        if at_start and chunk.startswith(b"From ") and chunk.endswith(b"\n"):
            if envelope is not None:
                if oversized:
                    export.skipped["oversized emails"] += 1
                else:
                    yield envelope, bytes(record)
            envelope, record, oversized, lines = chunk, bytearray(), False, 0
        elif envelope is None:
            if chunk.strip():
                raise export.error("the mbox does not start with a From envelope")
        elif not oversized:
            if at_start:
                lines += 1
                # mboxrd escapes From lines in the message by adding one >.
                if chunk.startswith(b">") and re.match(rb"^>+From ", chunk):
                    chunk = chunk[1:]
            if len(record) + len(chunk) > MAX_MESSAGE or lines > MAX_LINES:
                oversized = True
                record.clear()
            else:
                record.extend(chunk)
        at_start = chunk.endswith(b"\n")
    if envelope is not None:
        if oversized:
            export.skipped["oversized emails"] += 1
        else:
            yield envelope, bytes(record)


def _date(mail: EmailMessage, envelope: bytes) -> datetime | None:
    for value in (
        str(mail.get("Date", "")),
        envelope.decode("ascii", "replace").split(None, 2)[-1],
    ):
        try:
            return parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            continue
    return None


def _decode(part: MIMEPart) -> str:
    payload = part.get_payload(decode=True)
    if not isinstance(payload, bytes):
        return ""
    for encoding in (part.get_content_charset() or "utf-8", "utf-8"):
        try:
            return payload.decode(encoding)
        except (LookupError, UnicodeError):
            continue
    return payload.decode("windows-1252", errors="replace")


def _unquote(text: str) -> str:
    """Remove common plain-text quote markers without discarding interleaved replies."""
    kept = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        clean = line.strip()
        if ORIGINAL.fullmatch(clean):
            break
        if clean.startswith(">"):
            continue
        if QUOTE_INTRO.fullmatch(clean) and any(
            following.lstrip().startswith(">") for following in lines[i + 1 : i + 3]
        ):
            continue
        kept.append(line.rstrip())
    return "\n".join(kept).strip()


def _body(mail: EmailMessage) -> str:
    for kind in ("plain", "html"):
        part = mail.get_body(preferencelist=(kind,))
        if part is None or part.get_filename() is not None:
            continue
        text = _decode(part)
        if kind == "html":
            parser = _TextHTML()
            parser.feed(text)
            parser.close()
            text = parser.text()
        clean = _unquote(text)
        if clean:
            return clean
    return ""


def _ids(value: object) -> list[str]:
    return MESSAGE_IDS.findall(str(value or ""))


def _thread_root(con: sqlite3.Connection, key: str) -> str:
    """Follow reply links using a disk-backed index, with path compression and cycle handling."""
    seen: dict[str, int] = {}
    node = key
    while node not in seen:
        row = con.execute("SELECT parent, root FROM links WHERE key = ?", (node,)).fetchone()
        if row is None or row[0] is None:
            break
        if row[1] is not None:
            node = str(row[1])
            break
        seen[node] = len(seen)
        node = str(row[0])
    else:
        # A malformed cycle has no root. Pick the same ID regardless of input order.
        node = min(k for k, index in seen.items() if index >= seen[node])
    con.executemany("UPDATE links SET root = ? WHERE key = ?", ((node, k) for k in seen))
    return node


def _title(con: sqlite3.Connection, root: str, subject: str) -> str:
    row = con.execute("SELECT title FROM titles WHERE root = ?", (root,)).fetchone()
    if row is not None:
        return str(row[0])
    original = con.execute("SELECT subject FROM links WHERE key = ?", (root,)).fetchone()
    base = REPLY_PREFIX.sub("", str(original[0]) if original is not None else subject).strip()
    # The core groups chats by title. Distinguish unrelated emails with the same subject.
    suffix = hashlib.blake2b(root.encode("utf-8", "replace"), digest_size=8).hexdigest()
    title = f"{base or '(no subject)'} [{suffix}]"
    con.execute("INSERT INTO titles VALUES (?, ?)", (root, title))
    return title


def _stage(con: sqlite3.Connection, mail: EmailMessage, raw: bytes, date: datetime) -> None:
    ids = _ids(mail.get("Message-ID"))
    source_id = ids[0] if ids else None
    key = source_id or "unknown:" + hashlib.sha256(raw).hexdigest()
    references = [ref for ref in _ids(mail.get("References")) if ref != key]
    replies = [ref for ref in _ids(mail.get("In-Reply-To")) if ref != key]
    reply = (replies or references)[-1] if replies or references else None
    parent = references[0] if references else reply
    subject = str(mail.get("Subject", "")).strip()
    header = mail.get("From")
    if isinstance(header, AddressHeader) and header.addresses:
        address = header.addresses[0]
        sender = address.display_name or address.addr_spec
    else:
        sender = str(header or "").strip() or "(unknown sender)"
    text = _body(mail)
    body = "\n\n".join(part for part in (subject, text) if part)
    con.execute("INSERT OR IGNORE INTO links VALUES (?, ?, ?, NULL)", (key, parent, subject))
    con.execute(
        "INSERT INTO emails VALUES (?, ?, ?, ?, ?, ?, ?)",
        (key, sender, date.isoformat(), subject, body, source_id, reply),
    )


class Mbox:
    name = "email"

    def detect(self, export: Export) -> bool:
        return any(name.lower().endswith(".mbox") for name in export.names())

    def read(self, export: Export) -> Iterator[Message]:
        # A temporary SQLite database is deleted on close. It permits resolving
        # out-of-order replies without retaining all messages in Python memory.
        with closing(sqlite3.connect("")) as con:
            con.executescript(
                "CREATE TABLE links (key TEXT PRIMARY KEY, parent TEXT, subject TEXT, root TEXT);"
                "CREATE TABLE emails (key TEXT, sender TEXT, date TEXT, subject TEXT, body TEXT,"
                " source_id TEXT, reply TEXT);"
                "CREATE TABLE titles (root TEXT PRIMARY KEY, title TEXT);"
            )
            for name in export.names():
                if not name.lower().endswith(".mbox"):
                    continue
                with export.open(name) as file:
                    for envelope, raw in _records(file, export):
                        mail = BytesParser(policy=policy.default).parsebytes(raw)
                        date = _date(mail, envelope)
                        if date is None:
                            export.skipped["emails without valid dates"] += 1
                            continue
                        _stage(con, mail, raw, date)
            con.commit()
            for key, sender, date, subject, body, source_id, reply in con.execute(
                "SELECT key, sender, date, subject, body, source_id, reply"
                " FROM emails ORDER BY rowid"
            ):
                if not body:
                    export.skipped["messages without text"] += 1
                    continue
                root = _thread_root(con, key)
                yield Message(
                    chat=_title(con, root, subject),
                    sender=sender,
                    sent_at=datetime.fromisoformat(date),
                    body=body,
                    source_id=source_id,
                    reply_to=reply,
                )
