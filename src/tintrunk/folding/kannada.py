"""Kannada."""

from tintrunk.folding.base import Language

KANNADA = Language(
    name="kannada",
    consonants=dict(
        zip(
            "ಕಖಗಘಙಚಛಜಝಞಟಠಡಢಣತಥದಧನಪಫಬಭಮಯರಲಳವಶಷಸಹ",
            (
                "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l l v sh sh s h"
            ).split(),
            strict=True,
        )
    ),
    vowels=dict(zip("ಅಆಇಈಉಊಋಎಏಐಒಓಔ", "a a i i u u ri e e ai o o au".split(), strict=True)),
    signs={
        **dict(zip("ಾಿೀುೂೃೆೇೈೊೋೌಂ", "a i i u u ri e e ai o o au n".split(), strict=True)),
        "ಃ": "",
    },
    virama="್",
)
