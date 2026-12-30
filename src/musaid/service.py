"""The live pipeline behind the API: translate, retrieve, generate, check, trace.

It runs the same steps and prompts as the offline evaluation. When a step fails it degrades
instead of erroring (spec Phase 6 step 3): no translation means searching with the original
text, and no generation means escalating with the best passages attached.
"""

import logging
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from musaid.generation.answer import ESCALATION_TEXT, PROMPT_VERSION, TOP_K, Chat, Reply, generate
from musaid.lang.detect import query_language
from musaid.observability.pii import redact
from musaid.retrieval.metadata import metadata_filter
from musaid.translate.llm import Translation, needs_translation

log = logging.getLogger(__name__)
CANDIDATES = 100


@dataclass
class Result:
    id: str
    status: str
    reply: str
    language: str
    passages: list[dict]  # cited ones for an answer; the best ones when generation failed
    latency_ms: float
    cost_usd: float
    degraded: list[str] = field(default_factory=list)  # steps that failed


class LRU:
    """Small thread-safe cache for translations of repeated queries."""

    def __init__(self, size: int = 2000):
        self.size, self._d, self._lock = size, OrderedDict(), threading.Lock()

    def get(self, key):
        with self._lock:
            if key in self._d:
                self._d.move_to_end(key)
                return self._d[key]
        return None

    def put(self, key, value) -> None:
        with self._lock:
            self._d[key] = value
            self._d.move_to_end(key)
            if len(self._d) > self.size:
                self._d.popitem(last=False)


class Pipeline:
    def __init__(
        self,
        chunks: list[dict],
        search: Callable[[str, int], dict[str, float]],  # text, k -> chunk_id: score
        translate: Callable[[str], Translation],
        chat: Chat,
        model: str = "",
        use_metadata: bool = True,
        on_trace: Callable[[dict], None] = lambda t: None,
    ):
        self.chunks = {c["chunk_id"]: c for c in chunks}
        self.search, self.translate, self.chat = search, translate, chat
        self.model, self.use_metadata, self.on_trace = model, use_metadata, on_trace
        self._translations = LRU()
        self._search_lock = threading.Lock()  # the encoder isn't safe to call in parallel

    def ask(self, question: str, country: str | None = None) -> Result:
        t0 = time.perf_counter()
        started = _now()
        question = redact(question)  # personal data doesn't go to the model provider either
        lang = query_language(question)
        steps: list[dict] = []
        degraded: list[str] = []
        cost = 0.0

        text = question
        if needs_translation(question):
            t = self._translations.get(question)
            start, cached = _now(), t is not None
            if t is None:
                try:
                    t = self.translate(question)
                    self._translations.put(question, t)
                except Exception as e:
                    log.warning("translation failed: %s", type(e).__name__)
                    degraded.append("translation")
            if t is not None:
                text = t.text
                spent = 0.0 if cached else t.cost_usd()
                cost += spent
                steps.append({
                    "name": "translate", "start": start, "end": _now(), "input": question,
                    "output": text, "model": t.model, "cost_usd": spent,
                    "input_tokens": 0 if cached else t.input_tokens,
                    "output_tokens": 0 if cached else t.output_tokens,
                    "metadata": {"cached": cached, "prompt_version": t.prompt_version},
                })  # fmt: skip

        start = _now()
        with self._search_lock:
            ranking = self.search(text, CANDIDATES)
        if self.use_metadata:
            ranking = metadata_filter(question, ranking, self.chunks)
        top = sorted(ranking.items(), key=lambda x: -x[1])[:TOP_K]
        passages = [self.chunks[c] for c, _ in top]
        steps.append({
            "name": "retrieve", "start": start, "end": _now(), "input": text,
            "output": [{"chunk_id": c, "score": round(s, 4)} for c, s in top],
        })  # fmt: skip

        start = _now()
        try:
            reply = generate(question, passages, self.chat, country)
        except Exception as e:
            log.warning("generation failed: %s", type(e).__name__)
            degraded.append("generation")
            reply = Reply("escalate", ESCALATION_TEXT[lang], [])
        cost += reply.usage.get("cost_usd", 0.0)
        steps.append({
            "name": "generate", "start": start, "end": _now(), "input": question,
            "output": reply.text, "model": self.model,
            "cost_usd": reply.usage.get("cost_usd", 0.0),
            "input_tokens": reply.usage.get("input_tokens", 0),
            "output_tokens": reply.usage.get("output_tokens", 0),
            "metadata": {"prompt_version": PROMPT_VERSION, "calls": reply.usage.get("calls", 0),
                         "problems": reply.problems},
        })  # fmt: skip

        shown = [self.chunks[c] for c in reply.citations]
        result = Result(
            id=str(uuid.uuid4()),
            status=reply.status,
            reply=reply.text,
            language=lang,
            passages=passages if "generation" in degraded else shown,
            latency_ms=round(1000 * (time.perf_counter() - t0), 1),
            cost_usd=round(cost, 8),
            degraded=degraded,
        )
        self.on_trace({
            "id": result.id, "started": started, "question": question, "reply": reply.text,
            "language": lang, "status": reply.status, "steps": steps,
            "metadata": {
                "country_setting": country, "degraded": degraded, "cost_usd": result.cost_usd,
                "latency_ms": result.latency_ms, "citations": reply.citations,
                "top_score": round(top[0][1], 4) if top else None,
            },
        })  # fmt: skip
        return result


def _now() -> str:
    return datetime.now(UTC).isoformat()


def build_pipeline(settings=None) -> tuple["Pipeline", Callable[[], None]]:
    """The production pipeline from settings, and a function that flushes its traces."""
    from pathlib import Path

    from musaid.config import get_settings
    from musaid.llm import DeepSeekChat
    from musaid.observability.tracing import Tracer
    from musaid.retrieval.bm25 import load_chunks
    from musaid.retrieval.dense import DenseRetriever
    from musaid.translate.llm import DeepSeekTranslator

    s = settings or get_settings()
    root = Path(s.musaid_root) if s.musaid_root else Path(__file__).resolve().parents[2]
    chunks = load_chunks(root)
    dense = DenseRetriever(chunks, cache_dir=root / "data" / "cache")

    def in_memory(text: str, k: int) -> dict[str, float]:
        return dense.search([text], k)[0]

    def in_postgres(text: str, k: int) -> dict[str, float]:
        from musaid.db import connect
        from musaid.retrieval import pgstore

        with connect(s) as conn:
            return pgstore.search(conn, dense._encode([text])[0], k)

    # Short timeouts and one retry: a customer is waiting.
    key = s.deepseek_api_key.get_secret_value()
    fast = {"base_url": s.deepseek_base_url, "timeout": 12.0, "retries": 1}
    translator = DeepSeekTranslator(
        key,
        prompt_version=s.musaid_translation_prompt,
        glossary_path=root / "data" / "glossary" / "glossary.jsonl",
        **fast,
    )
    tracer = Tracer(
        s.langfuse_host, s.langfuse_public_key, s.langfuse_secret_key.get_secret_value()
    )
    pipeline = Pipeline(
        chunks,
        search=in_postgres if s.musaid_store == "pgvector" else in_memory,
        translate=translator.translate,
        chat=DeepSeekChat(key, model=s.musaid_generator, **fast),
        model=s.musaid_generator,
        use_metadata=s.musaid_metadata_filter,
        on_trace=tracer.send,
    )
    return pipeline, tracer.flush
