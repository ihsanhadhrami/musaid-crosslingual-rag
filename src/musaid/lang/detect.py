"""Which language to answer in, and whether an answer is in it (spec Phase 5 step 4).

The decision uses the script only. A message with Arabic words is answered in Arabic,
code-switched ones included; everything else is answered in English.
"""

import re
from typing import Literal

Language = Literal["ar", "en"]

_ARABIC = re.compile(r"[ء-ي]")
_LATIN = re.compile(r"[A-Za-z]")
# Things that stay in English inside an Arabic answer: citations and quoted app labels.
_KEPT = re.compile(r"\[kb-[^\]]*\]|\"[^\"]*\"|“[^”]*”|«[^»]*»|\b(?:Sahla Pay|SAR|AED|EGP|IBAN)\b")


def query_language(text: str) -> Language:
    return "ar" if _ARABIC.search(text) else "en"


def text_language(text: str) -> Language | None:
    """Majority script of an answer, ignoring labels that are meant to stay in English."""
    body = _KEPT.sub(" ", text)
    ar, en = len(_ARABIC.findall(body)), len(_LATIN.findall(body))
    if ar == en == 0:
        return None
    return "ar" if ar > en else "en"
