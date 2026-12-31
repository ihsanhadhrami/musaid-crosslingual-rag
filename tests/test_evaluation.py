"""Retrieval harness and the BM25 baseline on a toy corpus."""

from musaid.benchmark.schema import Query
from musaid.evaluation.harness import breakdown, metrics_for, per_query
from musaid.retrieval.bm25 import BM25Retriever

CHUNKS = [
    {"chunk_id": "kb-0001#c0", "text": "Refund timelines. Merchant refunds take 7 business days."},
    {"chunk_id": "kb-0002#c0", "text": "Card replacement fees. A lost card costs SAR 25."},
    {"chunk_id": "kb-0003#c0", "text": "Transfer limits. The daily transfer limit is SAR 20,000."},
]


def q(qid, text, gold, variety="english", pg=None):
    return Query(
        qid=qid, query=text, variety=variety, script="latin", type="factual", country=None,
        answerable=True, needs_clarification=False, unanswerable_reason=None,
        gold_chunk_ids=gold, gold_source="rewritten", reference_answer="x", critical_facts=[],
        parallel_group=pg, about_old_policy=False, difficulty="easy",
    )  # fmt: skip


def test_bm25_finds_the_right_chunk_and_arabic_gets_nothing():
    r = BM25Retriever(CHUNKS)
    en, ar = r.search(["how much to replace a lost card", "كم رسوم البطاقة"], k=3)
    assert next(iter(sorted(en, key=en.get, reverse=True))) == "kb-0002#c0"
    assert ar == {}


def test_metrics_and_breakdown():
    queries = [
        q("q-0001", "a", ["kb-0001#c0"], pg="pg-001"),
        q("q-0002", "b", ["kb-0002#c0"], variety="gulf", pg="pg-001"),
    ]
    rankings = {"q-0001": {"kb-0001#c0": 2.0, "kb-0003#c0": 1.0}, "q-0002": {}}
    m = metrics_for(queries, rankings)
    assert m["n"] == 2 and m["recall@10"] == 0.5 and m["mrr@10"] == 0.5
    pq = per_query(queries, rankings)
    assert pq["q-0001"]["first_gold_rank"] == 1 and pq["q-0002"]["first_gold_rank"] is None
    b = breakdown(queries, rankings)
    assert b["variety"]["gulf"]["recall@10"] == 0.0
    assert b["parallel_group_recall@10"]["pg-001"] == {"english": 1.0, "gulf": 0.0}


def test_dense_search_ranks_by_cosine_without_loading_a_model():
    import numpy as np

    from musaid.retrieval.dense import DenseRetriever

    class Stub:
        def encode(self, texts, **_):
            table = {"refund": [1.0, 0.0], "card": [0.0, 1.0]}
            return np.array([table[t] for t in texts], dtype=np.float32)

    r = DenseRetriever.__new__(DenseRetriever)
    r.ids, r.model, r.batch_size, r.query_prefix = ["kb-0001#c0", "kb-0002#c0"], Stub(), 8, ""
    r.matrix = np.array([[0.9, 0.1], [0.1, 0.9]], dtype=np.float32)
    (hits,) = r.search(["card"], k=2)
    assert list(hits) == ["kb-0002#c0", "kb-0001#c0"]


def test_dense_query_prefix_is_prepended_before_encoding():
    import numpy as np

    from musaid.retrieval.dense import DenseRetriever

    seen = []

    class Stub:
        def encode(self, texts, **_):
            seen.extend(texts)
            return np.ones((len(texts), 2), dtype=np.float32)

    r = DenseRetriever.__new__(DenseRetriever)
    r.ids, r.model, r.batch_size, r.query_prefix = ["kb-0001#c0"], Stub(), 8, "query: "
    r.matrix = np.ones((1, 2), dtype=np.float32)
    r.search(["refund"], k=1)
    assert seen == ["query: refund"]


def test_rrf_uses_ranks_not_scores():
    from musaid.retrieval.fusion import rrf

    bm25 = {"a": 30.0, "b": 20.0, "c": 10.0}  # unbounded scores
    dense = {"b": 0.9, "c": 0.8, "d": 0.1}  # cosine
    fused = rrf([bm25, dense], k=60)
    assert list(fused) == ["b", "c", "a", "d"]  # b: ranks 2+1, c: 3+2, a: 1, d: 3
    assert abs(fused["b"] - (1 / 62 + 1 / 61)) < 1e-12
    assert len(rrf([bm25, dense], k=60, depth=2)) == 2
    down = rrf([bm25, dense], k=60, weights=[0.1, 1.0])
    order = list(down)
    assert order.index("b") == 0 and order.index("a") > order.index("c")


def test_rerank_reorders_only_the_head_and_keeps_the_tail():
    from musaid.retrieval.rerank import rerank_order

    base = {"a": 0.9, "b": 0.8, "c": 0.7, "d": 0.6}
    out = rerank_order(base, {"a": -1.0, "b": 2.0, "c": 0.5}, depth=3)
    assert list(sorted(out, key=lambda d: -out[d])) == ["b", "c", "a", "d"]


def test_reranker_caches_pair_scores_without_loading_a_model(tmp_path):
    from musaid.retrieval.rerank import CrossEncoderReranker

    chunks = [{"chunk_id": "x", "text": "refund policy"}, {"chunk_id": "y", "text": "card fees"}]
    calls = []

    def fake(pairs):
        calls.append(pairs)
        return [1.0 if "card" in p[1] else 0.0 for p in pairs]

    rr = CrossEncoderReranker(chunks, cache_dir=tmp_path)
    rr._predict = fake
    (ranked,), _ = rr.rerank(["بطاقة card"], [{"x": 0.9, "y": 0.1}], depth=2)
    assert max(ranked, key=ranked.get) == "y" and len(calls) == 1

    again = CrossEncoderReranker(chunks, cache_dir=tmp_path)
    again._predict = fake
    again.rerank(["بطاقة card"], [{"x": 0.9, "y": 0.1}], depth=2)
    assert len(calls) == 1 and again.pairs_cached == 2


def test_load_test_summary_leaves_failed_requests_out_of_the_latency():
    from musaid.evaluation.loadtest import percentile, summarise

    assert percentile(list(range(1, 101)), 95) == 95
    assert percentile([5.0], 50) == 5.0
    r = summarise([(100.0, "answered"), (200.0, "clarify"), (9000.0, "http 429")])
    assert r == {"n": 3, "errors": 1, "p50_ms": 100, "p95_ms": 200}
