"""Read amounts, durations, percentages and other numbers from English or Arabic text.

Used by the fidelity check (spec Phase 5 step 3): "SAR 20", "20 ريالاً سعودياً" and
"٢٠ ريال" are the same quantity, and "يومي عمل" is 2 business days.
"""

import re
from dataclasses import dataclass

from musaid.glossary.build import fold_arabic

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٪٫", "0123456789%.")
_NUM = r"(?<![\w.,#])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"

# Longest first: "business days" must win over "days". Arabic is written folded.
_UNITS: list[tuple[str, str]] = [
    ("business_day", r"business days?|working days?|(?:يوم|يوما|ايام) ?عمل"),
    ("calendar_day", r"calendar days?|(?:يوم|يوما|ايام) ?(?:تقويمي\w*|ميلادي\w*)"),
    ("day", r"days?|يوما|يوم|ايام"),
    ("hour", r"hours?|hrs?|ساعات|ساعه|ساعة"),
    ("minute", r"minutes?|mins?|دقائق|دقايق|دقيقه|دقيقة"),
    ("second", r"seconds?|ثواني|ثوان|ثانيه|ثانية"),
    ("week", r"weeks?|اسابيع|اسبوعا|اسبوع"),
    ("month", r"months?|اشهر|شهور|شهرا|شهر"),
    ("year", r"years?|سنوات|سنين|سنه|سنة|اعوام|عاما|عام"),
    ("SAR", r"SAR|(?:saudi )?riyals?|ريالات|ريالا|ريال"),
    ("AED", r"AED|(?:uae )?dirhams?|دراهم|درهما|درهم"),
    ("EGP", r"EGP|(?:egyptian )?pounds?|جنيهات|جنيها|جنيه"),
    ("percent", r"%|per ?cent|(?:في|ب)(?: )?ال(?:مئه|مئة|مائه|مائة|ميه|مية)"),
]
_AFTER = [(u, re.compile(rf"\s*[-–]?\s*(?:{rx})(?![a-zء-ي])", re.I)) for u, rx in _UNITS]
_CUR_BEFORE = re.compile(r"\b(SAR|AED|EGP)\s*$", re.I)
_LIST_NUMBER = re.compile(r"^\s*\d{1,2}[.)]\s+", re.M)
_CITATION = re.compile(r"\[?kb-\d{4}#c\d+\]?")

_EN_WORDS = {
    w: str(i)
    for i, w in enumerate(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
        ],
        start=1,
    )
}
_EN_WORD = re.compile(
    rf"\b({'|'.join(_EN_WORDS)})(?=\s+(?:business|working|calendar|days?|hours?|minutes?|weeks?"
    r"|months?|years?))\b",
    re.I,
)
_AR_WORDS = {
    "ثلاث": "3", "اربع": "4", "خمس": "5", "ست": "6", "سبع": "7", "ثماني": "8", "تسع": "9",
    "عشر": "10",
}  # fmt: skip
_AR_WORD = re.compile(
    rf"(?<![ء-ي])({'|'.join(_AR_WORDS)})[هة]?(?=\s+(?:ايام|ساعات|دقائق|اسابيع|اشهر|شهور|سنوات))"
)
# Duals and "one": the number is inside the noun, so it's rewritten as digit + noun.
_P = r"(?<![ء-ي])([وفبلك]?(?:لل|ال)?)"
_E = r"(?![ء-ي])"
_REWRITES = [
    (re.compile(_P + r"يوم(?:ي|ين|ان|ا) (?:ال)?عمل(?:ين)?" + _E), r"\1 2 ايام عمل"),
    (re.compile(_P + r"يوم(?:ين|ان) تقويمي(?:ين|ان)" + _E), r"\1 2 ايام تقويميه"),
    (re.compile(_P + r"يوم(?:ين|ان)" + _E), r"\1 2 ايام"),
    (re.compile(_P + r"ساعت(?:ين|ان)" + _E), r"\1 2 ساعه"),
    (re.compile(_P + r"دقيقت(?:ين|ان)" + _E), r"\1 2 دقيقه"),
    (re.compile(_P + r"اسبوع(?:ين|ان)" + _E), r"\1 2 اسبوع"),
    (re.compile(_P + r"شهر(?:ين|ان)" + _E), r"\1 2 شهر"),
    (re.compile(_P + r"(?:سنت|عام)(?:ين|ان)" + _E), r"\1 2 سنه"),
    (re.compile(_P + r"مرت(?:ين|ان)" + _E), r"\1 2 مرات"),
    (re.compile(_P + r"يوم عمل واحد" + _E), r"\1 1 يوم عمل"),
    (re.compile(_P + r"(يوم|شهر|اسبوع|عام) واحد" + _E), r"\1 1 \2"),
    (re.compile(_P + r"(ساعه|ساعة|سنه|سنة|دقيقه|دقيقة) واحد[هة]" + _E), r"\1 1 \2"),
]


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str | None = None

    def __str__(self) -> str:
        v = f"{self.value:g}" if self.value < 1e6 else f"{self.value:.0f}"
        return f"{v} {self.unit}" if self.unit else v


def normalise(text: str) -> str:
    text = _CITATION.sub(" ", text).translate(_DIGITS).replace("٬", ",").replace("،", " , ")
    text = _LIST_NUMBER.sub("", text)
    text = fold_arabic(text)
    for rx, to in _REWRITES:
        text = rx.sub(to, text)
    text = _AR_WORD.sub(lambda m: _AR_WORDS[m[1]], text)
    return _EN_WORD.sub(lambda m: _EN_WORDS[m[1].lower()], text)


def quantities(text: str) -> set[Quantity]:
    text = normalise(text)
    out = set()
    for m in re.finditer(_NUM, text):
        value = float(m[1].replace(",", ""))
        unit = None
        if before := _CUR_BEFORE.search(text[: m.start()]):
            unit = before[1].upper()
        else:
            unit = next((u for u, rx in _AFTER if rx.match(text, m.end())), None)
        out.add(Quantity(value, unit))
    return out
