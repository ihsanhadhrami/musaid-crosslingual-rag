"""Metadata filter (spec Phase 4, ablation #9): country and superseded editions.

The country comes from explicit signals in the raw query only (ANNOTATION.md §7: places,
currencies, country-only services), never from the dialect and never from the gold label.
A filter applies only when exactly one country is named: "from Dubai to Riyadh" names two,
so nothing is dropped. Superseded editions are dropped unless the query asks about the past.

The rules were written from the annotation guide and dev queries, before the test queries
were reviewed.
"""

import re

from musaid.glossary.build import fold_arabic

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
# Arabic one-letter prefixes and the article: و ف ب ل ك + ال / لل
_PRE = r"(?<![ء-ي])(?:[وف]?(?:[بلك]?ال|لل|[بلك])?)"
_END = r"(?![ء-ي])"


def _ar(*words: str) -> str:
    return _PRE + "(?:" + "|".join(fold_arabic(w) for w in words) + ")" + _END


# Left out on purpose because they are ambiguous: إقامة (also UAE residency), سداد
# (also "repayment"), "national ID" (every country has one) and جدة, which folds to the
# same letters as "his grandfather" and is matched unfolded below.
_COUNTRY = {
    "SA": re.compile(
        r"\b(?:saudi(?: arabia)?|ksa|riyadh|jeddah|dammam|mecca|makkah|medina|riyals?|sar|iqama"
        r"|nafath|sadad|mada)\b|"
        + _ar("سعودية", "سعودي", "رياض", "دمام", "ريال", "ريالات", "نفاذ")
    ),
    "AE": re.compile(
        r"\b(?:uae|emirates|emirati|dubai|abu dhabi|sharjah|dirhams?|aed|uae pass)\b|"
        + _ar("إمارات", "إماراتي", "إماراتية", "دبي", "أبوظبي", "أبو ظبي", "شارقة", "درهم", "دراهم")
    ),
    "EG": re.compile(
        r"\b(?:egypt|egyptian|cairo|alexandria|egp|instapay)\b|"
        + _ar("مصر", "مصري", "مصرية", "قاهرة", "إسكندرية", "جنيه", "جنيهات", "إنستاباي",
              "انستا باي", "رقم القومي")
    ),
}  # fmt: skip
_JEDDAH = re.compile(r"(?<![ء-ي])[وبل]?جدة" + _END)
_PAST = re.compile(
    r"\b(?:201\d|202[0-5])\b|\b(?:last year|old policy|previous(?:ly)?|used to be)\b|"
    + _ar("عام الماضي", "سنة الماضية", "سنة اللي فاتت", "سياسة القديمة", "سابقا")
)


def _norm(text: str) -> str:
    return fold_arabic(text).translate(_DIGITS).lower()


def countries_named(query: str) -> set[str]:
    text = _norm(query)
    found = {c for c, rx in _COUNTRY.items() if rx.search(text)}
    if _JEDDAH.search(query):
        found.add("SA")
    return found


def asks_about_past(query: str) -> bool:
    return bool(_PAST.search(_norm(query)))


def metadata_filter(
    query: str, ranking: dict[str, float], chunks: dict[str, dict]
) -> dict[str, float]:
    """Drop superseded chunks and chunks for other countries; the order is unchanged."""
    named = countries_named(query)
    country = next(iter(named)) if len(named) == 1 else None
    past = asks_about_past(query)
    return {
        cid: s
        for cid, s in ranking.items()
        if (past or not chunks[cid]["superseded_by"])
        and (country is None or country in chunks[cid]["countries"])
    }
