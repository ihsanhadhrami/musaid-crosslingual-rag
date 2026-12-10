"""Cross-encoder reranking (spec §4, ablation #7): BAAI/bge-reranker-v2-m3 reads the query
and each candidate chunk together and scores the pair. It is multilingual, so an Arabic
query can be scored against an English chunk directly.

Needs the optional `dense` dependency group: `uv sync --group dense`.

Pair scores are cached in data/cache/ (gitignored), keyed by model, max length, query text
and chunk text, because several configurations rerank overlapping candidate pools. Each
cache entry keeps the seconds its batch took per pair, so latency stays honest on a re-run.
"""

import hashlib
import json
import time
from pathlib import Path


def pair_key(model_name: str, max_length: int, query: str, chunk_text: str) -> str:
    raw = json.dumps([model_name, max_length, query, chunk_text], ensure_ascii=False)
    return hashlib.sha1(raw.encode()).hexdigest()


def rerank_order(base: dict[str, float], scores: dict[str, float], depth: int) -> dict[str, float]:
    """Reorder the top `depth` of `base` by reranker score; the rest keep their base order.

    Returns rank-based scores (higher is better), so the reranked head always sits above
    the tail and ranx sees one consistent order. Ties are broken by base rank.
    """
    ranked = sorted(base.items(), key=lambda kv: (-kv[1], kv[0]))
    head = [d for d, _ in ranked[:depth]]
    tail = [d for d, _ in ranked[depth:]]
    head.sort(key=lambda d: -scores[d])  # stable: equal scores keep base order
    order = head + tail
    return {d: float(len(order) - i) for i, d in enumerate(order)}


class CrossEncoderReranker:
    def __init__(
        self,
        chunks: list[dict],
        model_name: str = "BAAI/bge-reranker-v2-m3",
        max_length: int = 512,
        batch_size: int = 16,
        cache_dir: Path | None = None,
    ):
        self.text = {c["chunk_id"]: c["text"] for c in chunks}
        self.model_name, self.max_length, self.batch_size = model_name, max_length, batch_size
        self._model = None
        self.path = (
            cache_dir / f"rerank__{model_name.replace('/', '_')}__{max_length}.jsonl"
            if cache_dir
            else None
        )
        self.cache: dict[str, tuple[float, float]] = {}  # key -> (score, seconds per pair)
        if self.path and self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line:
                    r = json.loads(line)
                    self.cache[r["key"]] = (r["score"], r["sec"])
        self.pairs_scored = self.pairs_cached = 0

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name, device="cpu", max_length=self.max_length)
        return self._model

    def _predict(self, pairs: list[tuple[str, str]]) -> list[float]:
        return [float(s) for s in self.model.predict(pairs, batch_size=self.batch_size)]

    def score(self, query: str, chunk_ids: list[str]) -> tuple[dict[str, float], float]:
        """Scores for (query, chunk) pairs, and the compute seconds they cost (cached or not)."""
        keys = {
            c: pair_key(self.model_name, self.max_length, query, self.text[c]) for c in chunk_ids
        }
        missing = [c for c in chunk_ids if keys[c] not in self.cache]
        if missing:
            t0 = time.perf_counter()
            new = self._predict([(query, self.text[c]) for c in missing])
            sec = (time.perf_counter() - t0) / len(missing)
            rows = []
            for c, s in zip(missing, new, strict=True):
                self.cache[keys[c]] = (s, sec)
                rows.append(json.dumps({"key": keys[c], "score": s, "sec": round(sec, 5)}))
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(rows) + "\n")
        self.pairs_scored += len(missing)
        self.pairs_cached += len(chunk_ids) - len(missing)
        scores = {c: self.cache[keys[c]][0] for c in chunk_ids}
        return scores, sum(self.cache[keys[c]][1] for c in chunk_ids)

    def rerank(
        self, queries: list[str], bases: list[dict[str, float]], depth: int
    ) -> tuple[list[dict[str, float]], float]:
        """Rerank each base ranking's top `depth`; returns rankings and total compute seconds."""
        out, seconds = [], 0.0
        for q, base in zip(queries, bases, strict=True):
            head = [d for d, _ in sorted(base.items(), key=lambda kv: (-kv[1], kv[0]))[:depth]]
            scores, sec = self.score(q, head)
            out.append(rerank_order(base, scores, depth))
            seconds += sec
        return out, seconds
