"""The table of one language. docs/add-a-language.md explains how to write one."""

import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from tintrunk.folding import hinglish

NASAL = "ंँಂःಃ"  # these signs follow a vowel and do not replace it
NUKTA = "़"


@dataclass(frozen=True)
class Language:
    name: str
    consonants: Mapping[str, str]
    vowels: Mapping[str, str]
    signs: Mapping[str, str]  # vowel signs and nasal signs that follow a consonant, "" if silent
    virama: str  # the sign that removes the vowel "a" from a consonant
    key: Callable[[str], str] = hinglish.key  # turns English letters into the search key

    def owns(self, word: str) -> bool:
        """Say if the table has each letter of the word."""
        return all(
            c in self.consonants or c in self.vowels or c in self.signs or c in self.virama + NUKTA
            for c in word
        )

    def romanise(self, word: str) -> str:
        """Write the word in English letters. A consonant has an "a" unless a sign follows."""
        word = unicodedata.normalize("NFC", word).replace(NUKTA, "")
        out = []
        for i, char in enumerate(word):
            if char in self.consonants:
                after = word[i + 1 : i + 2]
                has_vowel = after == self.virama or (after in self.signs and after not in NASAL)
                out.append(self.consonants[char] + ("" if after and has_vowel else "a"))
            elif char != self.virama:
                out.append(self.signs.get(char) or self.vowels.get(char, ""))
        return "".join(out)
