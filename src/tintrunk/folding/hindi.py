"""Hindi in Devanagari script."""

from tintrunk.folding.base import Language

HINDI = Language(
    name="hindi",
    consonants=dict(
        zip(
            "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
            (
                "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h"
            ).split(),
            strict=True,
        )
    ),
    vowels=dict(zip("अआइईउऊऋएऐओऔऑ", "a a i i u u ri e ai o au o".split(), strict=True)),
    signs={
        **dict(zip("ािीुूृेैोौॉंँ", "a i i u u ri e ai o au o n n".split(), strict=True)),
        "ः": "",
    },
    virama="्",
)
