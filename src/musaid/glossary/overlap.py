"""How much of the evaluation queries' Arabic wording is already in the glossary?

uv run python -m musaid.glossary.overlap

The same author drafted the queries and the glossary, so a glossary gain could come from
shared wording. This counts the Arabic-script queries that contain a glossary form word for
word, and splits the dev effect of the glossary prompt by that. Matching is on whole words
after light folding, with common attached prefixes (و ف ب ك ل ال) optional on the first word.
Single-word forms ("رسوم") are everyday vocabulary, so forms of two or more words are also
counted on their own: those are the stronger sign of copied phrasing.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from musaid.glossary.build import ROOT, fold_arabic

_WORD = re.compile(r"[^\W_]+")
_PREFIX = r"(?:[وف]?(?:لل|[بكل]?ال|[بكل])?)"
PAIRS = [
    ("dense_bge_m3_translated", "dense_bge_m3_translated_glossary"),
    ("multiquery_fusion_rerank_translated", "multiquery_fusion_rerank_translated_glossary"),
]


def words(text: str) -> str:
    return " ".join(_WORD.findall(fold_arabic(text)))


def form_pattern(form: str) -> re.Pattern:
    """Matches the form with or without attached prefixes on its first word."""
    w = words(form)
    if w.startswith("ال") and len(w) > 4:
        w = w[2:]
    return re.compile(rf"(?:^| ){_PREFIX}{re.escape(w)}(?= |$)")


def load_forms(path: Path) -> dict[str, re.Pattern]:
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    forms = {f for e in entries for fs in e["variants"].values() for f in fs}
    return {f: form_pattern(f) for f in sorted(forms)}


def matches(query: str, forms: dict[str, re.Pattern]) -> list[str]:
    text = words(query)
    return [f for f, p in forms.items() if p.search(text)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m musaid.glossary.overlap")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    from musaid.evaluation.compare import load_runs, randomization_p, table

    forms = load_forms(args.root / "data" / "glossary" / "glossary.jsonl")
    lines = (args.root / "data" / "eval" / "queries.jsonl").read_text(encoding="utf-8").splitlines()
    queries = [q for q in map(json.loads, lines) if re.search("[ء-ي]", q["query"])]
    found = {q["qid"]: matches(q["query"], forms) for q in queries}
    multi = {qid for qid, fs in found.items() if any(len(words(f).split()) > 1 for f in fs)}

    rows = []
    for split in ("dev", "test"):
        for variety in ("all", *sorted({q["variety"] for q in queries})):
            ids = [
                q["qid"]
                for q in queries
                if q["split"] == split and variety in ("all", q["variety"])
            ]
            rows.append([
                split, variety, str(len(ids)),
                f"{sum(bool(found[i]) for i in ids) / len(ids):.0%}",
                f"{sum(i in multi for i in ids) / len(ids):.0%}",
            ])  # fmt: skip
    print(f"{len(forms)} distinct glossary forms, {len(queries)} Arabic-script queries\n")
    print(table(["split", "variety", "queries", "any form", "form of 2+ words"], rows))

    runs = load_runs("dev")
    rows = []
    for before, after in PAIRS:
        a, b = runs[before]["per_query"], runs[after]["per_query"]
        ids = [i for i in found if i in a]
        for label, group in [
            ("any form", [i for i in ids if found[i]]),
            ("no form", [i for i in ids if not found[i]]),
            ("form of 2+ words", [i for i in ids if i in multi]),
            ("no form of 2+ words", [i for i in ids if i not in multi]),
        ]:
            x = [a[i]["recall@10"] for i in group]
            y = [b[i]["recall@10"] for i in group]
            mx, my = sum(x) / len(x), sum(y) / len(y)
            rows.append([
                after, label, str(len(group)), f"{mx:.3f}", f"{my:.3f}",
                f"{my - mx:+.3f}", f"{randomization_p(y, x):.2f}",
            ])  # fmt: skip
    print("\nDev recall@10 without and with the glossary prompt, by overlap\n")
    print(table(["config", "queries with", "n", "without", "with", "change", "p"], rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
