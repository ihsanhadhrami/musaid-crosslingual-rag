"""Judge calibration (spec §5.5): does the LLM judge agree with a human?

uv run python -m musaid.evaluation.calibrate sample  # write the sheet, once
uv run python -m musaid.evaluation.calibrate score   # after a person has filled it in

The sheet is blind: it doesn't show the judge's verdict or which system wrote the reply. It
mixes replies from the production config with replies built on BM25 over the raw query, which
retrieves badly, so that there are enough wrong ones to measure agreement on.
"""

import argparse
import json
import random
import sys

import yaml

from musaid.evaluation.answers import GENERATOR, read_jsonl
from musaid.evaluation.gate import PRODUCTION
from musaid.evaluation.harness import load_split
from musaid.evaluation.run import ROOT
from musaid.generation.answer import PROMPT_VERSION

SHEET = ROOT / "data" / "eval" / "judge_calibration.yaml"
WEAK = "bm25_raw"
SIZE = {"ar": 54, "en": 36}
FIELDS = ("faithful", "correct")
HEADER = """\
# Judge calibration: a person fills in every `faithful`, `correct` and `fidelity` (true/false).
# An LLM must not fill this in: the sheet exists to check an LLM.
#   faithful: every statement in the reply is supported by the passages.
#   correct:  the reply gives the customer the same answer as the reference.
#   fidelity: numbers, units, currencies and app terms are preserved exactly.
# Then run: python -m musaid.evaluation.calibrate score
"""


def answers(config: str) -> dict[str, dict]:
    name = f"{config}__{GENERATOR}__{PROMPT_VERSION}__dev.jsonl"
    return read_jsonl(ROOT / "eval" / "answers" / name)


def sample() -> list[dict]:
    queries = {q.qid: q for q in load_split(ROOT, "dev")}
    lines = (ROOT / "data" / "kb" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    chunks = {c["chunk_id"]: c for c in map(json.loads, lines)}
    rng = random.Random(20261230)
    out = []
    for lang, size in SIZE.items():
        pool = []
        for system, config in (("p", PRODUCTION), ("w", WEAK)):
            for qid, r in answers(config).items():
                if r.get("judge") and (queries[qid].variety == "english") == (lang == "en"):
                    pool.append((f"{system}-{qid}", r))
        rng.shuffle(pool)
        # Up to half the sheet are replies the judge calls wrong or unfaithful.
        bad = [x for x in pool if not (x[1]["judge"]["correct"] and x[1]["judge"]["faithful"])]
        good = [x for x in pool if x not in bad]
        bad = bad[: size // 2]
        out += bad + good[: size - len(bad)]
    rng.shuffle(out)
    return [
        {
            "n": i,
            "key": key,
            "question": r["query"],
            "reference": queries[r["qid"]].reference_answer,
            "reply": r["text"],
            "passages": [chunks[c]["text"] for c in r["shown"]],
            "faithful": None,
            "correct": None,
            "fidelity": None,
        }
        for i, (key, r) in enumerate(out, start=1)
    ]


def kappa(a: list[bool], b: list[bool]) -> float | None:
    n = len(a)
    agree = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    chance = pa * pb + (1 - pa) * (1 - pb)
    return None if chance == 1 else round((agree - chance) / (1 - chance), 3)


def score(rows: list[dict]) -> dict:
    from musaid.lang.detect import query_language

    replies = {"p": answers(PRODUCTION), "w": answers(WEAK)}
    out = {}
    for lang in ("en", "ar"):
        group = [r for r in rows if query_language(r["question"]) == lang]
        for f in FIELDS:
            human = [r[f] for r in group]
            judge = [replies[r["key"][0]][r["key"][2:]]["judge"][f] for r in group]
            pairs = list(zip(human, judge, strict=True))
            out[f"{lang}_{f}"] = {
                "n": len(group),
                "agreement": round(sum(h == j for h, j in pairs) / len(group), 3),
                "kappa": kappa(human, judge),
                "judge_too_lenient": sum(j and not h for h, j in pairs),
                "judge_too_strict": sum(h and not j for h, j in pairs),
            }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m musaid.evaluation.calibrate")
    parser.add_argument("action", choices=["sample", "score"])
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.action == "sample":
        if SHEET.exists():
            print("The sheet exists already and may hold labels. Delete it yourself to redraw.")
            return 1
        rows = sample()
        text = yaml.safe_dump(rows, allow_unicode=True, sort_keys=False, width=100)
        SHEET.write_text(HEADER + text, encoding="utf-8", newline="\n")
        print(f"wrote {len(rows)} replies to {SHEET.relative_to(ROOT).as_posix()}")
        return 0
    rows = yaml.safe_load(SHEET.read_text(encoding="utf-8"))
    empty = [r["n"] for r in rows if any(r[f] is None for f in (*FIELDS, "fidelity"))]
    if empty:
        print(f"{len(empty)} of {len(rows)} replies aren't labelled yet, first: {empty[0]}")
        return 1
    result = score(rows)
    out = ROOT / "eval" / "results" / "judge_calibration.json"
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
