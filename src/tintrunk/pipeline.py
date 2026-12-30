"""The import: read an export, fold each message, skip duplicates and write in batches."""

import hashlib
import sqlite3
import time
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from itertools import islice
from pathlib import Path

from tintrunk import substring
from tintrunk.errors import TinTrunkError
from tintrunk.export import Export
from tintrunk.folding import fold
from tintrunk.importers import IMPORTERS, Importer, Message

BATCH = 5_000
# shortcut: only the last 100,000 different messages are counted, so memory stays low. Two identical
# messages in one minute with more than this between them in the file become one.
RECENT = 100_000


@dataclass
class Summary:
    app: str
    read: int = 0
    added: int = 0
    skipped: Counter[str] = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)


def add(con: sqlite3.Connection, path: Path, zone: tzinfo | None = None) -> Summary:
    """Import one export. `zone` is for messages without a time zone. None is the computer's."""
    with Export(path) as export:
        try:
            importer = next((i for i in IMPORTERS if i.detect(export)), None)
        except zipfile.BadZipFile:
            raise export.error("the ZIP file is damaged") from None

        if importer is None:
            names = ", ".join(i.name for i in IMPORTERS)
            raise TinTrunkError(f"{path.name}: no importer knows this export. Supported: {names}")
        con.execute("BEGIN IMMEDIATE")
        try:
            summary = _write(con, export, importer, zone)
            con.execute("COMMIT")
        except BaseException:  # also Ctrl+C, so that no half import stays
            con.execute("ROLLBACK")
            raise
    return summary

def _write(
    con: sqlite3.Connection, export: Export, importer: Importer, zone: tzinfo | None
) -> Summary:
    summary = Summary(importer.name, skipped=export.skipped, notes=export.notes)
    import_id = con.execute(
        "INSERT INTO imports (file, sha256, app, imported_at) VALUES (?, ?, ?, ?)",
        (export.name, _sha256(export.path), importer.name, int(time.time() * 1000)),
    ).lastrowid
    last = con.execute("SELECT coalesce(max(id), 0) FROM messages").fetchone()[0]
    chats: dict[str, int] = {}
    aliases: dict[str, int] = {}
    seen: dict[bytes, int] = {}

    def row(m: Message) -> tuple[object, ...]:
        if m.chat not in chats:
            chats[m.chat] = _chat(con, importer.name, m.chat)
        if m.sender not in aliases:
            aliases[m.sender] = _alias(con, importer.name, m.sender)
        body = unicodedata.normalize("NFC", m.body)
        when = m.sent_at if m.sent_at.tzinfo or zone is None else m.sent_at.replace(tzinfo=zone)
        return (
            import_id,
            chats[m.chat],
            aliases[m.sender],
            int(when.timestamp() * 1000),
            body,
            fold(body),
            m.source_id,
            m.reply_to,
            m.attachment,
            _fingerprint(importer.name, m, seen),
        )

    messages = _guard(importer.read(export), export)
    while batch := [row(m) for m in islice(messages, BATCH)]:
        con.executemany(
            "INSERT OR IGNORE INTO messages (import_id, chat_id, alias_id, sent_at, body,"
            " search_key, source_id, reply_to, attachment, fingerprint)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            batch,
        )
        summary.read += len(batch)
    for table, column in substring.indexes(con):
        con.execute(
            f"INSERT INTO {table} (rowid, {column}) SELECT id, {column} FROM messages WHERE id > ?",
            (last,),
        )
    summary.added = con.execute("SELECT count(*) FROM messages WHERE id > ?", (last,)).fetchone()[0]
    con.execute("UPDATE imports SET messages = ? WHERE id = ?", (summary.added, import_id))
    return summary


def _guard(messages: Iterator[Message], export: Export) -> Iterator[Message]:
    """Hide the text of an unexpected error, because it can contain a part of a message."""
    try:
        yield from messages
    except TinTrunkError:
        raise
    except Exception as error:
        raise export.error(f"the file has an unknown format ({type(error).__name__})") from None


def _fingerprint(app: str, m: Message, seen: dict[bytes, int]) -> bytes:
    """The same message gets the same value in each export, so a second import adds nothing."""

    def digest(*parts: str) -> bytes:
        return hashlib.blake2b("\0".join(parts).encode("utf-8", "replace"), digest_size=16).digest()

    if m.source_id is not None:
        return digest(app, "id", m.source_id)
    # The time is the one in the export. Another --tz must not make a new message.
    parts = (app, "text", m.chat, m.sender, m.sent_at.isoformat(), m.body)
    first = digest(*parts)
    count = seen[first] = seen.pop(first, -1) + 1  # a person can send "ok" two times in one minute
    if len(seen) > RECENT:
        del seen[next(iter(seen))]
    return digest(*parts, str(count))


def _chat(con: sqlite3.Connection, app: str, title: str) -> int:
    con.execute("INSERT OR IGNORE INTO chats (app, title) VALUES (?, ?)", (app, title))
    found = con.execute("SELECT id FROM chats WHERE app = ? AND title = ?", (app, title)).fetchone()
    return int(found[0])


def _alias(con: sqlite3.Connection, app: str, name: str) -> int:
    find = "SELECT id FROM aliases WHERE app = ? AND name = ?"
    if not con.execute(find, (app, name)).fetchone():
        person = con.execute("INSERT INTO people (name) VALUES (?)", (name,)).lastrowid
        con.execute(
            "INSERT INTO aliases (person_id, app, name) VALUES (?, ?, ?)", (person, app, name)
        )
    return int(con.execute(find, (app, name)).fetchone()[0])


def _sha256(path: Path) -> str | None:
    if path.is_dir():
        return None
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def parse_day(text: str) -> int:
    """The start of a day such as 2025-01-31 on this computer, in milliseconds since 1970."""
    try:
        return int(datetime.strptime(text, "%Y-%m-%d").timestamp() * 1000)
    except (ValueError, OSError, OverflowError):
        raise TinTrunkError("write a date as year-month-day, for example 2025-01-31") from None
