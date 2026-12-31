"""CI quality gate (spec Phase 6 step 4): 60 dev queries, 12 per variety.

uv run python -m musaid.evaluation.gate                    # compare with the baseline
uv run python -m musaid.evaluation.gate --update-baseline  # after an intended change
uv run python -m musaid.evaluation.gate --config bm25_raw  # try a bad change on purpose

It fails when recall@5, critical-fact fidelity or faithfulness drops beyond tolerance, overall
or in any single variety.

CI has no API key, so retrieval is run for real on the committed translations, and the answer
metrics come from the committed replies. Replies made with another prompt, or for passages
that retrieval no longer returns, are stale and fail the gate: whoever changes the pipeline
has to regenerate and commit them.
"""

import argparse
import hashlib
import json
import sys

from musaid.benchmark.schema import Query, Variety
from musaid.evaluation.answers import GENERATOR, rate, read_jsonl, score_one
from musaid.evaluation.harness import load_split, metrics_for, scored
from musaid.evaluation.run import CONFIGS, ROOT, run_config
from musaid.generation.answer import PROMPT_VERSION, SYSTEM_PROMPT, TOP_K

PRODUCTION = "dense_bge_m3_translated_glossary_metadata"
PER_VARIETY = 12
# With 12 queries per variety, one query is worth 0.083. One may flip; two may not.
TOLERANCE = {"overall": 0.03, "variety": 0.09}
MIN_FRESH = 0.9  # share of queries whose passages are the ones the replies were made from
METRICS = ("recall@5", "fidelity", "faithfulness")


def smoke_set(queries: list[Query]) -> list[Query]:
    """12 scored queries per variety, picked by a hash of the ID, so the set is stable."""
    out = []
    for v in Variety:
        group = [q for q in scored(queries) if q.variety == v]
        group.sort(key=lambda q: hashlib.sha1(q.qid.encode()).hexdigest())
        out += group[:PER_VARIETY]
    return out


def measure(queries: list[Query], rankings: dict, replies: dict, chunks: dict) -> dict:
    def one(group: list[Query]) -> dict:
        facts, faithful = [], []
        for q in group:
            r = replies[q.qid]
            facts += score_one(q, r, chunks).get("facts", {}).values()
            faithful.append((r.get("judge") or {}).get("faithful"))
        return {
            "recall@5": metrics_for(group, rankings)["recall@5"],
            "fidelity": rate(facts),
            "faithfulness": rate(faithful),
        }

    varieties = sorted({str(q.variety) for q in queries})
    return {
        "overall": one(queries),
        **{v: one([q for q in queries if q.variety == v]) for v in varieties},
    }


def stale(queries: list[Query], rankings: dict, replies: dict) -> list[str]:
    if missing := [q.qid for q in queries if q.qid not in replies]:
        return [f"no committed reply for {len(missing)} queries, e.g. {missing[0]}"]
    sha = hashlib.sha1(SYSTEM_PROMPT.encode()).hexdigest()[:8]
    if any(replies[q.qid]["prompt_sha"] != sha for q in queries):
        return ["the answer prompt changed, but the committed replies are from the old one"]
    same = [
        set(sorted(rankings[q.qid], key=lambda c: -rankings[q.qid][c])[:TOP_K])
        == set(replies[q.qid]["shown"])
        for q in queries
    ]
    if (share := rate(same)) < MIN_FRESH:
        return [f"only {share:.0%} of the replies were made from the passages retrieved now"]
    return []


def regressions(now: dict, baseline: dict) -> list[str]:
    out = []
    for group, before in baseline.items():
        allowed = TOLERANCE["overall" if group == "overall" else "variety"]
        for m in METRICS:
            a, b = now[group][m], before[m]
            if b is not None and (a is None or a < b - allowed - 1e-9):
                out.append(f"{group} {m}: {b} -> {a} (allowed drop {allowed})")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m musaid.evaluation.gate")
    parser.add_argument("--config", choices=sorted(CONFIGS), default=PRODUCTION)
    parser.add_argument("--update-baseline", action="store_true")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    queries = smoke_set(load_split(ROOT, "dev"))
    lines = (ROOT / "data" / "kb" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    chunks = {c["chunk_id"]: c for c in map(json.loads, lines)}
    replies = read_jsonl(
        ROOT / "eval" / "answers" / f"{PRODUCTION}__{GENERATOR}__{PROMPT_VERSION}__dev.jsonl"
    )
    rankings = run_config(CONFIGS[args.config], queries, ROOT)[0]
    problems = stale(queries, rankings, replies)
    missing = any(q.qid not in replies for q in queries)
    now = None if missing else measure(queries, rankings, replies, chunks)
    path = ROOT / "eval" / "gate_baseline.json"

    if args.update_baseline:
        if problems:
            print("\n".join(problems))
            return 1
        payload = {"config": args.config, "n": len(queries), "metrics": now}
        path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"baseline written: {now['overall']}")
        return 0

    baseline = json.loads(path.read_text(encoding="utf-8"))["metrics"]
    if now:
        print(f"{'':16}" + "".join(f"{m:>24}" for m in METRICS))
        for group in baseline:
            cells = (f"{baseline[group][m]} -> {now[group][m]}" for m in METRICS)
            print(f"{group:16}" + "".join(f"{c:>24}" for c in cells))
        problems += regressions(now, baseline)
    for p in problems:
        print("FAIL", p)
    print("gate failed" if problems else "gate passed")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
