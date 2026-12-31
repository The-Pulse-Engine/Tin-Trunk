"""A name with an accent has two forms. macOS uses the long one, NFD, in the names of files."""

import sqlite3
import unicodedata
from pathlib import Path

import pytest
import trunkgen

from tintrunk import people, pipeline, store
from tintrunk.cli import main
from tintrunk.search import Filters, search

SHORT = "José"
LONG = unicodedata.normalize("NFD", SHORT)
assert SHORT != LONG


def export(folder: Path, chat: str, *names: str) -> Path:
    folder.mkdir()
    path = folder / f"WhatsApp Chat with {chat}.txt"
    lines = [trunkgen.whatsapp_line((trunkgen.START, name, "hello")) for name in names]
    path.write_text("".join(lines), encoding="utf-8")
    return path


def names(con: sqlite3.Connection) -> dict[str, list[tuple[object, ...]]]:
    columns = {"chats": "app, title", "aliases": "app, name", "people": "name"}
    return {
        t: con.execute(f"SELECT {c} FROM {t} ORDER BY id").fetchall() for t, c in columns.items()
    }


@pytest.mark.parametrize("typed", [SHORT, LONG])
@pytest.mark.parametrize("stored", [SHORT, LONG])
def test_each_form_is_found(
    con: sqlite3.Connection, tmp_path: Path, stored: str, typed: str
) -> None:
    path = export(tmp_path / "a", stored, stored, "Asha")
    cli = ["--home", str(tmp_path / "home")]
    pipeline.add(con, path)
    assert len(search(con, "hello", Filters(chat=typed[1:]))) == 2
    assert [h.sender for h in search(con, "hello", Filters(sender=typed[1:]))] == [SHORT]
    assert main([*cli, "people", "merge", "Asha", typed]) == 0
    assert len(search(con, "hello", Filters(sender=typed))) == 2
    assert main([*cli, "people", "split"]) == 0
    assert main([*cli, "forget", typed, "--person", "--yes"]) == 0
    assert [h.sender for h in search(con, "hello")] == ["Asha"]
    assert main([*cli, "forget", typed, "--yes"]) == 0
    assert names(con) == {"chats": [], "aliases": [], "people": []}


@pytest.fixture
def old(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> sqlite3.Connection:
    """A database from before the change: two versions of the tables, and names as in the export."""
    monkeypatch.setattr(store, "MIGRATIONS", store.MIGRATIONS[:2])
    monkeypatch.setattr(pipeline, "nfc", str)
    monkeypatch.setattr(people, "nfc", str)
    return store.connect(tmp_path / "home")


def test_old_database(
    old: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = export(tmp_path / "a", LONG, LONG, "Asha")
    assert pipeline.add(old, path).added == 2
    before = old.execute("SELECT * FROM messages ORDER BY id").fetchall()
    old.close()
    monkeypatch.undo()
    con = store.connect(tmp_path / "home")
    try:
        assert con.execute("SELECT * FROM messages ORDER BY id").fetchall() == before
        assert names(con) == {
            "chats": [("whatsapp", SHORT)],
            "aliases": [("whatsapp", SHORT), ("whatsapp", "Asha")],
            "people": [(SHORT,), ("Asha",)],
        }
        assert pipeline.add(con, path).added == 0
    finally:
        con.close()


def test_old_database_with_both_forms(
    old: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pipeline.add(old, export(tmp_path / "a", SHORT, SHORT))
    pipeline.add(old, export(tmp_path / "b", LONG, LONG, "Pepe"))
    cli = ["--home", str(tmp_path / "home")]
    # One person had both the long form and another name.
    assert main([*cli, "people", "merge", LONG, "Pepe"]) == 0
    old.close()
    monkeypatch.undo()
    con = store.connect(tmp_path / "home")
    try:
        assert names(con) == {
            "chats": [("whatsapp", SHORT)],
            "aliases": [("whatsapp", SHORT), ("whatsapp", "Pepe")],
            "people": [(SHORT,), ("Pepe",)],
        }
        assert len(search(con, "hello", Filters(chat=SHORT))) == 3
        assert len(search(con, "hello", Filters(sender=SHORT))) == 2
        assert not con.execute("PRAGMA foreign_key_check").fetchall()
        assert main([*cli, "people", "split"]) == 1  # the merge had only these two names
        assert main([*cli, "forget", SHORT, "--yes"]) == 0
        assert names(con) == {"chats": [], "aliases": [], "people": []}
    finally:
        con.close()
