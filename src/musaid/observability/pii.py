"""Redact personal data before anything is logged or traced (spec Phase 6 step 3).

Patterns cover emails, IBANs, card numbers, Saudi/UAE/Egyptian national IDs and phone
numbers. Order matters: longer, more specific patterns run first. Digits are matched in
Western and Arabic-Indic form. Amounts stay readable, because they aren't personal.
"""

import re

_D = r"[0-9٠-٩]"
_SEP = r"[ \-]?"
_START = rf"(?<![A-Za-z{'0-9٠-٩'}])"
_END = rf"(?!{_D})"

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("IBAN", re.compile(rf"\b(?:SA|AE|EG){_SEP}{_D}{{2}}(?:{_SEP}[A-Z0-9٠-٩]){{18,25}}\b", re.I)),
    ("EMIRATES_ID", re.compile(rf"{_START}(?:784|٧٨٤)(?:{_SEP}{_D}){{12}}{_END}")),
    ("CARD", re.compile(rf"{_START}{_D}(?:{_SEP}{_D}){{15}}{_END}")),
    ("PHONE", re.compile(rf"(?:\+|00|٠٠)(?:966|971|20|٩٦٦|٩٧١|٢٠)(?:{_SEP}{_D}){{8,10}}{_END}")),
    ("NATIONAL_ID", re.compile(rf"{_START}[23٢٣]{_D}{{13}}{_END}")),  # Egypt, 14 digits
    ("PHONE", re.compile(rf"{_START}[0٠](?:{_SEP}{_D}){{8,10}}{_END}")),
    ("NATIONAL_ID", re.compile(rf"{_START}[12١٢]{_D}{{9}}{_END}")),  # Saudi ID and Iqama
]  # fmt: skip


def redact(text: str) -> str:
    for label, rx in _PATTERNS:
        text = rx.sub(f"[{label}]", text)
    return text


def redact_all(value):
    """Redact every string inside a JSON-like value."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: redact_all(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_all(v) for v in value]
    return value
