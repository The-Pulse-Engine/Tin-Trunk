"""Search: find messages and put exact words first."""

import sqlite3
from dataclasses import dataclass

from tintrunk import substring
from tintrunk.folding import fold_word, spelling, words
from tintrunk.store import nfc

EXACT, CLOSE, OTHER, PARTIAL = 1, 2, 3, 4


@dataclass(frozen=True)
class Filters:
    sender: str = ""
    chat: str = ""
    app: str = ""
    after: int | None = None  # milliseconds since 1970
    before: int | None = None


@dataclass(frozen=True)
class Hit:
    level: int
    id: int
    app: str
    chat: str
    sender: str
    sent_at: int
    body: str


def search(
    con: sqlite3.Connection,
    query: str,
    filters: Filters | None = None,
    *,
    exact: bool = False,
    limit: int = 50,
) -> list[Hit]:
    """Messages with all words of the query, newest first in each level."""
    terms = words(query)
    if not terms:
        return []
    filters = filters or Filters()
    match = " ".join(f'"{t}"' for t in terms)
    hits = [Hit(EXACT, *row) for row in _find(con, "messages_fts", match, filters, limit)]
    if len(hits) >= limit:
        return hits
    match = " AND ".join("(" + " OR ".join(f'"{k}"' for k in fold_word(t)) + ")" for t in terms)
    known = {h.id for h in hits}
    # shortcut: levels 2 and 3 are sorted inside the newest rows only, not in the full history.
    rows = _find(con, "keys_fts", match, filters, limit * 10)
    others = [Hit(_level(terms, row[-1]), *row) for row in rows if row[0] not in known]
    if exact:
        others = [h for h in others if h.level == EXACT]
    # The index of the text cuts a word at an invisible joiner, so an exact word can be in others.
    hits = sorted(hits + others, key=lambda h: (h.level, -h.sent_at))[:limit]
    if (
        exact
        or len(hits) >= limit
        or not any(len(t) >= 3 for t in terms)
        or not substring.enabled(con)
    ):
        return hits

    # The trigram tokenizer cannot match short terms. Require those as whole words.
    parts = " ".join(f'"{t}"' for t in terms if len(t) >= 3)
    short = " ".join(f'"{t}"' for t in terms if len(t) < 3)
    known = {h.id for h in hits}
    rows = _find(con, "parts_fts", parts, filters, limit, short)
    hits.extend(Hit(PARTIAL, *row) for row in rows if row[0] not in known)
    return hits[:limit]


def _find(
    con: sqlite3.Connection, table: str, match: str, filters: Filters, limit: int, short: str = ""
) -> list[tuple[int, str, str, str, int, str]]:
    where = [f"{table} MATCH ?"]
    params: list[object] = [match]
    if short:
        where.append("m.id IN (SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?)")
        params.append(short)
    if filters.sender:
        where.append(
            "m.alias_id IN (SELECT id FROM aliases WHERE person_id IN"
            " (SELECT person_id FROM aliases WHERE name LIKE ? ESCAPE '\\'))"
        )
        params.append(_like(filters.sender))
    if filters.chat:
        where.append("m.chat_id IN (SELECT id FROM chats WHERE title LIKE ? ESCAPE '\\')")
        params.append(_like(filters.chat))
    if filters.app:
        where.append("m.chat_id IN (SELECT id FROM chats WHERE app = ?)")
        params.append(filters.app.lower())
    if filters.after is not None:
        where.append("m.sent_at >= ?")
        params.append(filters.after)
    if filters.before is not None:
        where.append("m.sent_at < ?")
        params.append(filters.before)
    # The inner query sorts only numbers. The text is read for the rows that are shown.
    sql = f"""
        SELECT m.id, c.app, c.title, a.name, m.sent_at, m.body FROM (
            SELECT m.id AS id FROM {table} JOIN messages m ON m.id = {table}.rowid
            WHERE {" AND ".join(where)} ORDER BY m.sent_at DESC, m.id DESC LIMIT ?) AS top
        JOIN messages m ON m.id = top.id JOIN chats c ON c.id = m.chat_id
        JOIN aliases a ON a.id = m.alias_id ORDER BY m.sent_at DESC, m.id DESC"""
    return con.execute(sql, [*params, limit]).fetchall()


def _like(text: str) -> str:
    text = nfc(text)
    for char in "\\%_":
        text = text.replace(char, "\\" + char)
    return f"%{text}%"


def _level(terms: list[str], body: str) -> int:
    """The level of the worst word decides."""
    found = [(w, fold_word(w)) for w in set(words(body))]
    if all(any(w == term for w, _ in found) for term in terms):
        return EXACT
    for term in terms:
        same_key = [w for w, keys in found if keys & fold_word(term)]
        if not any(_one_letter(spelling(term), spelling(w)) for w in same_key):
            return OTHER
    return CLOSE


def _one_letter(a: str, b: str) -> bool:
    """Say if the words are equal or differ in one letter."""
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), len(a))
    return a[i + (len(a) == len(b)) :] == b[i + 1 :]
