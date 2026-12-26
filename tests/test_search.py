import sqlite3
from pathlib import Path

import pytest
import trunkgen

from tintrunk import pipeline
from tintrunk.search import CLOSE, EXACT, OTHER, Filters, _one_letter, search


def test_levels(filled: sqlite3.Connection) -> None:
    hits = search(filled, "kal milte")
    assert [(h.level, h.body) for h in hits] == [
        (EXACT, "kal milte hain?"),
        (CLOSE, "कल मिलते हैं"),
        (CLOSE, "haan, kal milthe hai"),
    ]
    assert [h.level for h in search(filled, "kal milte", exact=True)] == [EXACT]
    assert search(filled, "kaalaa")[0].level == OTHER


@pytest.mark.parametrize("query", ["ಬೇಕು", "beku", "मिलते", "RENT", "noon friday"])
def test_scripts(filled: sqlite3.Connection, query: str) -> None:
    assert search(filled, query)


def test_filters(filled: sqlite3.Connection) -> None:
    start = int(trunkgen.START.replace(tzinfo=None).timestamp() * 1000)
    assert {h.sender for h in search(filled, "kal", Filters(sender="ravi"))} == {"Ravi"}
    assert search(filled, "kal", Filters(chat="ash", app="WhatsApp"))
    assert not search(filled, "kal", Filters(app="telegram"))
    assert not search(filled, "kal", Filters(sender="%"))
    assert len(search(filled, "kal", Filters(after=start + 60_000))) == 2
    assert len(search(filled, "kal", Filters(before=start + 60_000))) == 1


@pytest.mark.parametrize("query", ["", "?!", '"', "NOT", "a OR", "rent* AND (", "body:x"])
def test_odd_queries_do_not_fail(filled: sqlite3.Connection, query: str) -> None:
    search(filled, query)


def test_one_letter() -> None:
    assert all(_one_letter(a, b) for a, b in [("a", "a"), ("ab", "b"), ("abc", "axc"), ("a", "ab")])
    assert not any(_one_letter(a, b) for a, b in [("ab", "ba"), ("abc", "a"), ("abcd", "axyd")])


def test_joiner_in_a_word(con: sqlite3.Connection, tmp_path: Path) -> None:
    """Kannada and Hindi use an invisible joiner that a person does not type in a search."""
    path = tmp_path / "x.zip"
    chat = [(trunkgen.START, "Asha", "ಆರ್\u200cಸಿಬಿ won")]
    path.write_bytes(trunkgen.zipped(trunkgen.whatsapp("Asha", chat)))
    pipeline.add(con, path)
    for query in ("ಆರ್ಸಿಬಿ", "ಆರ್\u200cಸಿಬಿ"):
        assert [h.level for h in search(con, query, exact=True)] == [EXACT]
