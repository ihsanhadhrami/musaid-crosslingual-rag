"""Compare saved retrieval runs: metrics, breakdowns and paired significance tests.

uv run python -m musaid.evaluation.compare --against dense_bge_m3_translated
uv run python -m musaid.evaluation.compare --split test --against dense_bge_m3_raw

Prints Markdown tables. p-values come from a two-sided paired randomization test on
per-query recall@10 (sign flips, 100,000 samples, fixed seed). They aren't corrected for
the number of comparisons.
"""

import argparse
import json
import sys

import numpy as np

from musaid.benchmark.schema import Variety
from musaid.evaluation.run import ROOT

SAMPLES = 100_000


def randomization_p(a: list[float], b: list[float], samples: int = SAMPLES, seed: int = 7) -> float:
    d = np.asarray(a) - np.asarray(b)
    d = d[d != 0]  # ties don't change under a sign flip
    if not len(d):
        return 1.0
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(0, samples, 10_000):
        signs = rng.choice([-1.0, 1.0], size=(10_000, len(d)))
        hits += int((np.abs(signs @ d) >= abs(d.sum()) - 1e-9).sum())
    return (hits + 1) / (samples + 1)


def load_runs(split: str) -> dict[str, dict]:
    paths = sorted((ROOT / "eval" / "results").glob(f"*__{split}.json"))
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    return {r["config"]["name"]: r for r in runs}


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m musaid.evaluation.compare")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--against", required=True)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    runs = load_runs(args.split)
    base = {q: r["recall@10"] for q, r in runs[args.against]["per_query"].items()}
    ordered = sorted(runs, key=lambda n: -runs[n]["metrics"]["overall"]["recall@10"])

    varieties = [str(v) for v in Variety]
    rows, gaps = [], []
    for name in ordered:
        r = runs[name]
        m, o = r["metrics"], r["metrics"]["overall"]
        pq = {q: x["recall@10"] for q, x in r["per_query"].items()}
        if pq.keys() != base.keys():
            print(f"{name}: scored on other queries than {args.against}; rerun it")
            return 1
        p = randomization_p([pq[q] for q in base], list(base.values()))
        t = r.get("translation") or {}
        ms = r["ms_per_query"] + t.get("mean_added_latency_ms", 0)
        rows.append([
            name, *(f"{o[k]:.3f}" for k in ("recall@5", "recall@10", "mrr@10", "ndcg@10")),
            *(f"{m['variety'][v]['recall@10']:.3f}" for v in varieties),
            "-" if name == args.against else f"{p:.3f}", f"{ms:,.0f}",
            f"{t.get('usd_per_1k_queries', 0):.3f}",
        ])  # fmt: skip
        par = m["parallel_by_variety"]
        ar = [par[v]["recall@5"] for v in varieties if v != "english"]
        gap = par["english"]["recall@5"] - sum(ar) / len(ar)
        gaps.append([name, *(f"{par[v]['recall@5']:.3f}" for v in varieties), f"{gap:+.3f}"])

    n = runs[args.against]["queries_scored"]
    print(f"{args.split}, {n} scored queries; p is against {args.against}\n")
    head = ["config", "R@5", "R@10", "MRR@10", "nDCG@10", *varieties, "p", "ms", "USD/1k"]
    print(table(head, rows))
    print("\nParallel subset, recall@5 (gap = English minus the mean of the Arabic varieties)\n")
    print(table(["config", *varieties, "gap"], gaps))
    types = sorted(runs[args.against]["metrics"]["type"])
    print("\nRecall@10 by query type\n")
    print(table(["config", *types], [
        [c, *(f"{runs[c]['metrics']['type'][t]['recall@10']:.3f}" for t in types)] for c in ordered
    ]))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
