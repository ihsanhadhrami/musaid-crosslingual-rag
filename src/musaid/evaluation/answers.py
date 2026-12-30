"""Generate and score answers for one retrieval config (spec Phase 5).

uv run python -m musaid.evaluation.answers dense_bge_m3_translated
uv run python -m musaid.evaluation.answers <config> --model deepseek-v4-pro --no-judge

Replies go to eval/answers/<config>__<model>__<prompt>__<split>.jsonl, which is committed. A
rerun only generates what is missing, so scoring again is free. Metrics go to
eval/results/answers/ under the same name.
"""

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from musaid.benchmark.schema import Query
from musaid.evaluation.harness import git_sha, load_split
from musaid.evaluation.run import CONFIGS, ROOT, run_config
from musaid.generation.answer import PROMPT_VERSION, SYSTEM_PROMPT, TOP_K, generate
from musaid.generation.checks import has_fact, language_matches, unsupported_numbers
from musaid.generation.judge import JUDGE_VERSION, judge_messages, parse_verdict

GENERATOR = "deepseek-flash"
JUDGE = "deepseek-v4-pro"


def rankings_for(root: Path, name: str, split: str, queries: list[Query]) -> dict[str, dict]:
    """Rankings of a retrieval config, cached so that answer runs don't load the encoder."""
    text = json.dumps([CONFIGS[name], [(q.qid, q.query) for q in queries]], ensure_ascii=False)
    key = hashlib.sha1(text.encode()).hexdigest()[:12]
    path = root / "data" / "cache" / f"rankings__{name}__{split}__{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    rankings = run_config(CONFIGS[name], queries, root)[0]
    top = {
        qid: {c: float(s) for c, s in sorted(r.items(), key=lambda x: -x[1])[:20]}
        for qid, r in rankings.items()
    }
    path.write_text(json.dumps(top), encoding="utf-8")
    return top


def read_jsonl(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    return {r["qid"]: r for r in map(json.loads, lines)}


def write_jsonl(path: Path, records: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for qid in sorted(records):
            f.write(json.dumps(records[qid], ensure_ascii=False) + "\n")


def expected(q: Query) -> str:
    if not q.answerable:
        return "escalate"
    return "clarify" if q.needs_clarification else "answer"


def rate(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 4) if values else None


def score_one(q: Query, r: dict, chunks: dict[str, dict]) -> dict:
    out = {"expected": expected(q), "status": r["status"]}
    out["language_match"] = language_matches(q.query, r["text"])
    if out["expected"] != "answer" or r["status"] != "answer":
        return out
    cited = [chunks[c]["text"] for c in r["citations"]]
    facts = {f: has_fact(r["text"], f) for f in q.critical_facts}
    out |= {
        "gold_shown": bool(set(q.gold_chunk_ids) & set(r["shown"])),
        "gold_cited": bool(set(q.gold_chunk_ids) & set(r["citations"])),
        "facts": facts,
        "unsupported_numbers": unsupported_numbers(r["text"], cited, q.query),
    }
    return out


def summarise(queries: list[Query], replies: dict[str, dict], scores: dict[str, dict]) -> dict:
    by = defaultdict(list)
    for q in queries:
        by[scores[q.qid]["expected"]].append(q)

    def share(group: str, status: str) -> float | None:
        return rate(scores[q.qid]["status"] == status for q in by[group])

    answered = [q for q in by["answer"] if scores[q.qid]["status"] == "answer"]
    facts = [v for q in answered for v in scores[q.qid]["facts"].values()]
    judged = [replies[q.qid]["judge"] for q in answered if replies[q.qid].get("judge")]
    correct = sum(j["correct"] for j in judged)
    return {
        "n": len(queries),
        "n_answer": len(by["answer"]),
        "n_clarify": len(by["clarify"]),
        "n_escalate": len(by["escalate"]),
        "answered": share("answer", "answer"),
        "false_escalation": share("answer", "escalate"),
        "unnecessary_clarification": share("answer", "clarify"),
        "clarification_accuracy": share("clarify", "clarify"),
        "refusal_accuracy": share("escalate", "escalate"),
        "language_match": rate(scores[q.qid]["language_match"] for q in queries),
        "gold_shown": rate(scores[q.qid]["gold_shown"] for q in answered),
        "gold_cited": rate(scores[q.qid]["gold_cited"] for q in answered),
        "critical_fact_fidelity": rate(facts),
        "critical_facts_checked": sum(f is not None for f in facts),
        "critical_facts_total": len(facts),
        "numbers_grounded": rate(not scores[q.qid]["unsupported_numbers"] for q in answered),
        "judge_n": len(judged),
        "judge_faithful": rate(j["faithful"] for j in judged),
        "judge_correct": rate(j["correct"] for j in judged),
        # Over every answerable query, so escalating too much isn't rewarded.
        "end_to_end_correct": round(correct / len(by["answer"]), 4)
        if judged and by["answer"]
        else None,
    }


def escalation_curve(queries: list[Query], replies: dict[str, dict]) -> list[dict]:
    """Escalate below a retrieval-score threshold, on top of the model's own decision.

    wrong: share of all queries that get an answer that shouldn't have, or that the judge
    calls incorrect. unnecessary: share of answerable queries whose correct answer is lost
    or that were escalated.
    """
    rows = []
    tops = sorted(replies[q.qid]["top_score"] for q in queries)
    steps = [0.0] + [tops[int(len(tops) * i / 20)] for i in range(1, 16)]
    answerable = [q for q in queries if expected(q) == "answer"]
    for t in steps:
        wrong = lost = 0
        for q in queries:
            r = replies[q.qid]
            answered = r["status"] == "answer" and r["top_score"] >= t
            good = expected(q) == "answer" and (r.get("judge") or {}).get("correct", False)
            wrong += answered and not good
        for q in answerable:
            r = replies[q.qid]
            lost += r["status"] == "escalate" or r["top_score"] < t
        rows.append({
            "threshold": round(t, 4),
            "wrong_answer_rate": round(wrong / len(queries), 4),
            "unnecessary_escalation_rate": round(lost / max(len(answerable), 1), 4),
        })  # fmt: skip
    return rows


def operational(replies: dict[str, dict], queries: list[Query]) -> dict:
    out = {}
    for lang, group in (
        ("english", [q for q in queries if q.variety == "english"]),
        ("arabic", [q for q in queries if q.variety != "english"]),
    ):
        lat = sorted(replies[q.qid]["usage"].get("latency_ms", 0) for q in group)
        cost = sum(replies[q.qid]["usage"].get("cost_usd", 0) for q in group)
        out[lang] = {
            "generation_p50_ms": lat[len(lat) // 2],
            "generation_p95_ms": lat[min(len(lat) - 1, int(0.95 * len(lat)))],
            "generation_usd_per_1k": round(1000 * cost / len(group), 4),
            "second_call": rate(replies[q.qid]["usage"].get("calls", 0) > 1 for q in group),
        }
    return out


def chat_client(model: str, max_tokens: int = 800):
    from musaid.config import get_settings
    from musaid.llm import DeepSeekChat

    s = get_settings()
    return DeepSeekChat(
        s.deepseek_api_key.get_secret_value(),
        model=model,
        base_url=s.deepseek_base_url,
        max_tokens=max_tokens,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m musaid.evaluation.answers")
    parser.add_argument("config", choices=sorted(CONFIGS))
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--model", default=GENERATOR)
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    root = args.root
    queries = load_split(root, args.split)
    lines = (root / "data" / "kb" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    chunks = {c["chunk_id"]: c for c in map(json.loads, lines)}
    rankings = rankings_for(root, args.config, args.split, queries)
    name = f"{args.config}__{args.model}__{PROMPT_VERSION}__{args.split}"
    path = root / "eval" / "answers" / f"{name}.jsonl"
    replies = read_jsonl(path)
    prompt_sha = hashlib.sha1(SYSTEM_PROMPT.encode()).hexdigest()[:8]
    if any(r["prompt_sha"] != prompt_sha for r in replies.values()):
        print(f"The prompt changed but PROMPT_VERSION is still {PROMPT_VERSION}. Bump it.")
        return 1

    def answer(q: Query) -> dict:
        ranked = sorted(rankings[q.qid].items(), key=lambda x: -x[1])[:TOP_K]
        reply = generate(q.query, [chunks[c] for c, _ in ranked], chat_client(args.model))
        return {
            "qid": q.qid,
            "query": q.query,
            **reply.as_dict(),
            "shown": [c for c, _ in ranked],
            "top_score": round(ranked[0][1], 6) if ranked else 0.0,
            "prompt_sha": prompt_sha,
        }

    def judge(q: Query) -> tuple[str, dict]:
        r = replies[q.qid]
        messages = judge_messages(
            q.query, q.reference_answer, [chunks[c]["text"] for c in r["shown"]], r["text"]
        )
        raw, usage = chat_client(JUDGE)(messages)
        verdict = parse_verdict(raw)
        return q.qid, {**verdict, "model": JUDGE, "version": JUDGE_VERSION, "usage": usage}

    with ThreadPoolExecutor(max_workers=8) as pool:
        todo = [q for q in queries if q.qid not in replies]
        for r in pool.map(answer, todo):
            replies[r["qid"]] = r
        write_jsonl(path, replies)
        if not args.no_judge:
            unjudged = [
                q
                for q in queries
                if expected(q) == "answer"
                and replies[q.qid]["status"] == "answer"
                and replies[q.qid].get("judge", {}).get("version") != JUDGE_VERSION
            ]
            for qid, verdict in pool.map(judge, unjudged):
                replies[qid]["judge"] = verdict
            write_jsonl(path, replies)

    scores = {q.qid: score_one(q, replies[q.qid], chunks) for q in queries}
    groups = defaultdict(list)
    for q in queries:
        groups[str(q.variety)].append(q)
    payload = {
        "name": name,
        "retrieval_config": args.config,
        "generator": args.model,
        "judge": None if args.no_judge else JUDGE,
        "prompt_version": PROMPT_VERSION,
        "top_k": TOP_K,
        "split": args.split,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git": git_sha(root),
        "metrics": summarise(queries, replies, scores),
        "by_variety": {v: summarise(g, replies, scores) for v, g in sorted(groups.items())},
        "operational": operational(replies, queries),
        "escalation_curve": None if args.no_judge else escalation_curve(queries, replies),
        "per_query": scores,
    }
    out = root / "eval" / "results" / "answers" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(payload["metrics"], indent=1))
    print(json.dumps(payload["operational"], indent=1))
    print(f"wrote {out.relative_to(root).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
