import sqlite3
from pathlib import Path

import pytest
import trunkgen

from tintrunk import cli, forget, pipeline, store, substring
from tintrunk.search import EXACT, PARTIAL, Filters, search


def add(con: sqlite3.Connection, path: Path, *texts: str) -> int:
    lines = [(trunkgen.START, "Asha", text) for text in texts]
    path.write_bytes(trunkgen.zipped(trunkgen.whatsapp("Lunch", lines)))
    return pipeline.add(con, path).added


def test_existing_and_new_messages(con: sqlite3.Connection, tmp_path: Path) -> None:
    path = tmp_path / "lunch.zip"
    add(con, path, "restaurant at noon")
    assert not substring.enabled(con)
    assert not search(con, "estau")
    substring.enable(con)
    assert search(con, "ESTAU")[0].level == PARTIAL
    assert add(con, path, "restaurant at noon", "restaurants later") == 1
    assert pipeline.add(con, path).added == 0
    assert len(search(con, "estau")) == 2
    assert not search(con, "estau", exact=True)
    assert not search(con, "estau", Filters(sender="Ravi"))
    assert not search(con, "st")
    assert [h.body for h in search(con, "at sta")] == ["restaurant at noon"]
    assert not search(con, "ta sta")
    assert [h.level for h in search(con, "restaurant", limit=1)] == [EXACT]
    assert len(search(con, "restaurant")) == 2


def test_multiple_parts_and_filters(con: sqlite3.Connection, tmp_path: Path) -> None:
    substring.enable(con)
    add(con, tmp_path / "lunch.zip", "restaurant मिलने", "restaurant closing")
    hits = search(con, '"estau" मिल', Filters(chat="Lunch", sender="ash"))
    assert [hit.body for hit in hits] == ["restaurant मिलने"]
    assert not search(con, "estau", Filters(before=0))
    assert not search(con, "estau", Filters(chat="Other"))
    assert not search(con, "estau", Filters(app="telegram"))


def test_failed_rebuild_leaves_no_index(filled: sqlite3.Connection) -> None:
    def deny_insert(
        action: int, table: str | None, column: str | None, db: str | None, source: str | None
    ) -> int:
        if action == sqlite3.SQLITE_INSERT and table == "parts_fts":
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    filled.set_authorizer(deny_insert)
    try:
        with pytest.raises(sqlite3.DatabaseError):
            substring.enable(filled)
    finally:
        filled.set_authorizer(None)
    assert not filled.in_transaction
    assert not substring.enabled(filled)
    assert search(filled, "kal")


@pytest.mark.parametrize("person", [True, False])
def test_forget_rebuilds_index(con: sqlite3.Connection, tmp_path: Path, person: bool) -> None:
    add(con, tmp_path / "lunch.zip", "restaurant")
    substring.enable(con)
    if person:
        forget.forget(con, forget.PERSON, forget.find_person(con, "Asha"))
    else:
        forget.forget(con, forget.CHAT, forget.find_chat(con, "Lunch"))
    # A join with messages would hide stale entries left in the index.
    assert not con.execute("SELECT rowid FROM parts_fts WHERE parts_fts MATCH 'estau'").fetchall()
    assert substring.enabled(con)


def test_disable_reclaims_space(con: sqlite3.Connection, tmp_path: Path) -> None:
    path = tmp_path / "lunch.zip"
    add(con, path, *(f"restaurant number {i}" for i in range(1000)))
    db = tmp_path / "home" / store.FILE
    substring.enable(con)
    size = db.stat().st_size
    substring.disable(con)
    assert db.stat().st_size < size
    assert not con.execute("SELECT name FROM sqlite_master WHERE name GLOB 'parts_fts*'").fetchall()
    assert not search(con, "estau")
    assert search(con, "restaurant")


def test_confirmation(
    filled: sqlite3.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = ["--home", str(tmp_path / "home"), "substring"]
    assert cli.main([*args, "status"]) == 0
    assert "is off" in capsys.readouterr().out

    def decline(prompt: str) -> str:
        assert "KiB extra" in capsys.readouterr().out
        return "no"

    monkeypatch.setattr("builtins.input", decline)
    assert cli.main([*args, "on"]) == 0
    assert not substring.enabled(filled)
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert cli.main([*args, "on"]) == 0
    assert substring.enabled(filled)
    assert cli.main([*args, "off"]) == 0
    assert not substring.enabled(filled)
