"""Load test (spec Phase 6 step 5): p50/p95 latency of POST /ask, English against Arabic.

MUSAID_RATE_PER_MINUTE=100000 uvicorn musaid.api.app:app --port 8001   # in another shell
python -m musaid.evaluation.loadtest --url http://127.0.0.1:8001

Dev queries are sent one at a time, then several at once. No Arabic query is sent twice, so the
server's translation cache doesn't flatter the Arabic path. Each request costs one or two
real DeepSeek calls.
"""

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from musaid.evaluation.harness import git_sha, load_split
from musaid.evaluation.run import ROOT


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * p / 100) - 1)]


def ask(url: str, question: str) -> tuple[float, str]:
    req = urllib.request.Request(
        f"{url}/ask",
        data=json.dumps({"question": question}).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            status = json.loads(resp.read())["status"]
    except urllib.error.HTTPError as e:
        status = f"http {e.code}"
    except (urllib.error.URLError, TimeoutError) as e:
        status = f"error {type(e).__name__}"
    return 1000 * (time.perf_counter() - t0), status


def summarise(results: list[tuple[float, str]]) -> dict:
    ok = [ms for ms, status in results if not status.startswith(("http", "error"))]
    return {
        "n": len(results),
        "errors": len(results) - len(ok),
        "p50_ms": round(percentile(ok, 50)) if ok else None,
        "p95_ms": round(percentile(ok, 95)) if ok else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m musaid.evaluation.loadtest")
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--n", type=int, default=40, help="requests per language and level")
    parser.add_argument("--concurrency", type=int, nargs="+", default=[1, 4])
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    dev = load_split(ROOT, "dev")
    pools = {
        "english": [q.query for q in dev if q.variety == "english"],
        "arabic": [q.query for q in dev if q.variety != "english"],
    }
    if args.n * len(args.concurrency) > len(pools["arabic"]) or args.n > len(pools["english"]):
        print("Not enough dev queries for that many requests.")
        return 1
    for text in pools["english"][:2]:  # warm up; English isn't cached
        ask(args.url, text)

    out = []
    for level, workers in enumerate(args.concurrency):
        for lang, pool in pools.items():
            start = level * args.n if lang == "arabic" else 0
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=workers) as ex:
                results = list(ex.map(lambda q: ask(args.url, q), pool[start : start + args.n]))
            row = {"path": lang, "concurrency": workers, **summarise(results)}
            row["requests_per_second"] = round(args.n / (time.perf_counter() - t0), 2)
            out.append(row)
            print(row)
    path = ROOT / "eval" / "results" / "loadtest.json"
    payload = {"created": datetime.now(UTC).isoformat(timespec="seconds"),
               "git": git_sha(ROOT), "rows": out}  # fmt: skip
    path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {path.relative_to(ROOT).as_posix()}")
    return 1 if any(r["errors"] for r in out) else 0


if __name__ == "__main__":
    raise SystemExit(main())
