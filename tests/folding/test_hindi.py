import pytest
from pairs import report, same_key

MATCH = [
    ("मिलते", "milte"),
    ("मिलते", "milthe"),
    ("कल", "kal"),
    ("हैं", "hain"),
    ("हैं", "hai"),
    ("क्या", "kya"),
    ("ठीक", "theek"),
    ("ठीक", "thik"),
    ("अच्छा", "accha"),
    ("अच्छा", "acha"),
    ("नहीं", "nahi"),
    ("नहीं", "nahin"),
    ("फिर", "phir"),
    ("फिर", "fir"),
    ("ज़िंदगी", "zindagi"),
    ("पानी", "pani"),
    ("किताब", "kitaab"),
    ("संबंध", "sambandh"),
    ("दुःख", "dukh"),
]
DIFFERENT = [("कम", "kaam"), ("घर", "gar"), ("बात", "bat"), ("दिन", "dil"), ("पानी", "rani")]
MOST_JOINED = 3


@pytest.mark.parametrize(("a", "b"), MATCH)
def test_match(a: str, b: str) -> None:
    assert same_key(a, b)


def test_different() -> None:
    report("hindi", DIFFERENT)
    assert sum(same_key(*pair) for pair in DIFFERENT) <= MOST_JOINED
