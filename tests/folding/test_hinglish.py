"""Hinglish words in English letters.

A pair that fails is useful. Mark it like this, with a short reason:

    pytest.param("mein", "main", marks=pytest.mark.xfail(reason="ei and ai are different")),
"""

import pytest
from pairs import report, same_key

MATCH = [
    ("milte", "milthe"),
    ("kal", "kaal"),
    ("hain", "hai"),
    ("kya", "kyaa"),
    ("theek", "thik"),
    ("accha", "acha"),
    ("accha", "achha"),
    ("nahi", "nahin"),
    ("nahi", "nahee"),
    ("phir", "fir"),
    ("zindagi", "jindagi"),
    ("wapas", "vapas"),
    ("khoon", "khun"),
    ("sambandh", "sanbandh"),
    ("paani", "pani"),
    ("raat", "rat"),
    ("yaar", "yar"),
    ("aaj", "aj"),
    ("baahar", "bahar"),
    ("khana", "khaana"),
    ("pyaar", "pyar"),
    ("naam", "nam"),
    ("saath", "sath"),
    ("kahan", "kahaan"),
    ("waqt", "vakt"),
    ("awaaz", "avaz"),
    ("diwali", "divali"),
    ("walon", "valon"),
    ("zaroor", "jarur"),
    ("zyada", "jyada"),
    ("bazaar", "bajar"),
    ("mazak", "majak"),
    ("qismat", "kismat"),
    ("yaqeen", "yakin"),
    ("qasam", "kasam"),
    ("neend", "nind"),
    ("dheere", "dhire"),
    ("cheez", "chiz"),
    ("meetha", "mitha"),
    ("door", "dur"),
    ("doodh", "dudh"),
    ("bhool", "bhul"),
    ("poora", "pura"),
    ("phool", "ful"),
    ("phone", "fone"),
    ("photo", "foto"),
    ("sampark", "sanpark"),
    ("yahan", "yaha"),
    ("wahan", "waha"),
    ("kyun", "kyu"),
    pytest.param(
        "humein", "hume", marks=pytest.mark.xfail(reason="final ei stays distinct from e")
    ),
    pytest.param("kaise", "kese", marks=pytest.mark.xfail(reason="ai stays distinct from e")),
    pytest.param("bahut", "bohot", marks=pytest.mark.xfail(reason="a/u and o/o stay distinct")),
    pytest.param("mein", "main", marks=pytest.mark.xfail(reason="ei and ai are different")),
]

# These words are different. Their key can be the same, because search ranks the exact word first.
DIFFERENT = [
    ("kal", "kala"),
    ("kam", "kaam"),
    ("ghar", "gar"),
    ("bat", "baat"),
    ("dal", "daal"),
    ("man", "maan"),
    ("kar", "car"),
    ("din", "dil"),
    ("ghar", "gaon"),
    ("dil", "mil"),
    ("khel", "tel"),
    ("raat", "baat"),
    ("roti", "moti"),
    ("naam", "kaam"),
    ("ghar", "dar"),
    ("haar", "baar"),
    ("phool", "dhool"),
    ("aam", "aaj"),
    ("chai", "bhai"),
    ("saal", "daal"),
    ("daan", "jaan"),
    ("paani", "raani"),
    ("baal", "bal"),
    ("jaal", "jal"),
    ("khana", "gana"),
]
MOST_JOINED = 8  # baal/bal (hair/strength) and jaal/jal (net/water) also share keys


@pytest.mark.parametrize(("a", "b"), MATCH)
def test_match(a: str, b: str) -> None:
    assert same_key(a, b)


def test_different() -> None:
    report("hinglish", DIFFERENT)
    assert sum(same_key(*pair) for pair in DIFFERENT) <= MOST_JOINED
