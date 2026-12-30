"""Rule-based checks on a generated answer (spec Phase 5 steps 2-4). No model calls.

- citations: every cited ID was in the passages shown, and an answer cites at least one.
- grounding: every number in the answer is in a cited passage or in the question.
- critical facts: the labelled facts of an eval query appear in the answer.
- language: the answer is in the language of the question.
"""

import re

from musaid.generation.quantities import Quantity, normalise, quantities
from musaid.lang.detect import query_language, text_language

_WEEKDAY = re.compile(r"day\b")  # "Monday to Friday" is translated, unlike an app label


def same(a: Quantity, b: Quantity) -> bool:
    """Same value, and units that don't contradict each other.

    A missing unit matches anything: tables often keep the unit in the header. Plain "days"
    matches calendar days, but not business days: dropping "business" changes the promise.
    """
    if a.value != b.value:
        return False
    if a.unit is None or b.unit is None or a.unit == b.unit:
        return True
    return {a.unit, b.unit} == {"day", "calendar_day"}


def bad_citations(citations: list[str], shown: list[str]) -> list[str]:
    return [c for c in citations if c not in shown]


def unsupported_numbers(answer: str, sources: list[str], question: str) -> list[str]:
    allowed = set().union(*(quantities(t) for t in [*sources, question]))
    return sorted(str(q) for q in quantities(answer) if not any(same(q, a) for a in allowed))


def has_fact(answer: str, fact: str) -> bool | None:
    """Whether a critical fact is in the answer; None when rules can't tell.

    Facts with numbers are compared as quantities, so they work across languages. App labels
    are kept in English by the prompt, so in an English or Arabic answer they match as text.
    A phrase that isn't found ("gross negligence") may be translated or reworded, so it is None.
    """
    wanted = quantities(fact)
    if wanted:
        got = quantities(answer)
        # The unit must be there when the fact has one: "20" alone doesn't state SAR 20.
        return all(any(same(w, g) and (g.unit or not w.unit) for g in got) for w in wanted)
    if _squash(fact) in _squash(answer):
        return True
    is_label = fact[:1].isupper() and not _WEEKDAY.search(fact)
    return False if is_label else None


def _squash(text: str) -> str:
    return re.sub(r"[^\w]+", " ", normalise(text.replace("’", "'"))).strip().lower()


def language_matches(question: str, answer: str) -> bool:
    """An answer with nothing but numbers or labels ("SAR 20.") fits either language."""
    return text_language(answer) in (None, query_language(question))


def problems(question: str, answer: str, citations: list[str], shown: dict[str, str]) -> list[str]:
    """What is wrong with an answer, in words the model can act on. Empty means it passed."""
    out = []
    if not citations:
        out.append("The answer cites no passage.")
    if bad := bad_citations(citations, list(shown)):
        out.append(f"These cited IDs were not in the passages: {', '.join(bad)}.")
    cited = [shown[c] for c in citations if c in shown]
    if cited and (nums := unsupported_numbers(answer, cited, question)):
        out.append(f"These numbers or units are not in the cited passages: {', '.join(nums)}.")
    if not language_matches(question, answer):
        lang = "Arabic" if query_language(question) == "ar" else "English"
        out.append(f"The answer must be written in {lang}.")
    return out
