"""Optional part-of-word search. The index itself is the setting."""

import sqlite3

from tintrunk.errors import TinTrunkError


def enabled(con: sqlite3.Connection) -> bool:
    return (
        con.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'parts_fts'"
        ).fetchone()
        is not None
    )


def indexes(con: sqlite3.Connection) -> list[tuple[str, str]]:
    tables = [("messages_fts", "body"), ("keys_fts", "search_key")]
    if enabled(con):
        tables.append(("parts_fts", "body"))
    return tables


def enable(con: sqlite3.Connection) -> None:
    # Publish the setting only when the index covers the entire archive.
    with con:
        con.execute("BEGIN IMMEDIATE")
        if enabled(con):
            return
        try:
            con.execute(
                "CREATE VIRTUAL TABLE parts_fts USING fts5("
                "body, content='messages', content_rowid='id', tokenize='trigram')"
            )
        except sqlite3.OperationalError as error:
            if "no such tokenizer" in str(error):
                raise TinTrunkError("part-of-word search needs SQLite 3.34 or newer") from error
            raise
        con.execute("INSERT INTO parts_fts(parts_fts) VALUES ('rebuild')")


def disable(con: sqlite3.Connection) -> None:
    if enabled(con):
        con.execute("DROP TABLE IF EXISTS parts_fts")
        con.execute("VACUUM")
