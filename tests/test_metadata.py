"""Metadata filter rules and the glossary prompt. No models, no network."""

from pathlib import Path

import pytest

from musaid.retrieval.metadata import asks_about_past, countries_named, metadata_filter
from musaid.translate.llm import GLOSSARY_VERSION, SYSTEM_PROMPT, system_prompt

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("كم أقدر أحول وأنا بالسعودية؟", {"SA"}),
        ("حولت ١٢٠٠ درهم", {"AE"}),
        ("انا في مصر", {"EG"}),
        ("عندي مكتب في جدة؟", {"SA"}),
        ("I'm moving from Dubai to Riyadh", {"AE", "SA"}),
        ("حسابي المصرفي", set()),  # "banking", not Egypt
        ("نادي الرياضة", set()),  # "sports", not Riyadh
        ("الفلوس حق جده", set()),  # "his grandfather", not Jeddah
        ("ابي ارجع فلوسي", set()),  # dialect isn't a country
    ],
)
def test_countries_named(query, expected):
    assert countries_named(query) == expected


def test_filter_drops_other_countries_and_superseded():
    chunks = {
        "sa": {"countries": ["SA"], "superseded_by": None},
        "ae": {"countries": ["AE"], "superseded_by": None},
        "old": {"countries": ["SA"], "superseded_by": "kb-1"},
        "all": {"countries": ["SA", "AE", "EG"], "superseded_by": None},
    }
    r = {"old": 4.0, "ae": 3.0, "sa": 2.0, "all": 1.0}
    assert list(metadata_filter("limit in Saudi?", r, chunks)) == ["sa", "all"]
    assert list(metadata_filter("the limit?", r, chunks)) == ["ae", "sa", "all"]
    assert list(metadata_filter("limit in Saudi in ٢٠٢٥?", r, chunks)) == ["old", "sa", "all"]
    assert asks_about_past("fees last year") and not asks_about_past("fees in 2026")


def test_glossary_prompt_extends_v1():
    p = system_prompt(GLOSSARY_VERSION, ROOT / "data" / "glossary" / "glossary.jsonl")
    assert p.startswith(SYSTEM_PROMPT) and "\nNafath: نفاذ" in p
    assert system_prompt("v1") == SYSTEM_PROMPT
    with pytest.raises(ValueError):
        system_prompt("v3")
