"""Text normalisation for food search in English, Roman Urdu and Urdu (DECISIONS D1.12).

The same function runs on stored names (at import) and on the user's query, so both sides match.
"""

import re
import unicodedata

# Arabic-keyboard letter forms that look the same as Urdu letters but are different code points.
_URDU_LETTERS = str.maketrans(
    {
        "\u064a": "\u06cc",  # ARABIC YEH -> FARSI YEH (ی)
        "\u0649": "\u06cc",  # ALEF MAKSURA -> ی
        "\u0643": "\u06a9",  # ARABIC KAF -> KEHEH (ک)
        "\u0647": "\u06c1",  # ARABIC HEH -> HEH GOAL (ہ)
        "\u0629": "\u06c1",  # TEH MARBUTA -> ہ
        "\u06c3": "\u06c1",  # TEH MARBUTA GOAL -> ہ
        "\u0623": "\u0627",  # ALEF WITH HAMZA -> ALEF
        "\u0625": "\u0627",
    }
)
_REPEATED_LATIN = re.compile(r"([a-z])\1+")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lower case, strip accents and Urdu diacritics, unify letter forms, drop punctuation.

    Repeated Latin letters collapse so Roman Urdu spellings meet: daal = dal, channa = chana.
    """
    # The hamza seat ئ is dropped so چائے and چاۓ (two common spellings of chai) meet.
    decomposed = unicodedata.normalize("NFKD", text.replace("\u0626", ""))
    kept = []
    for ch in decomposed:
        category = unicodedata.category(ch)
        if category == "Mn" or category == "Cf":  # diacritics, zero-width joiners
            continue
        kept.append(ch if ch.isalnum() else " ")
    cleaned = "".join(kept).casefold().translate(_URDU_LETTERS)
    cleaned = _REPEATED_LATIN.sub(r"\1", cleaned)
    return _SPACES.sub(" ", cleaned).strip()
