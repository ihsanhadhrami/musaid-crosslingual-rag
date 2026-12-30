"""HTTP API (spec Phase 6): POST /ask, POST /feedback, GET /health.

uv run uvicorn musaid.api.app:app --port 8000
"""

import json
import logging
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from musaid.api.limits import DailyBudget, RateLimiter
from musaid.config import Settings, get_settings
from musaid.observability.pii import redact

log = logging.getLogger(__name__)
PUBLIC_STATUS = {"answer": "answered", "clarify": "clarify", "escalate": "escalated"}


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    country: Literal["SA", "AE", "EG"] | None = None


class Citation(BaseModel):
    chunk_id: str
    title: str
    section: str
    passage: str  # the English source text


class AskResponse(BaseModel):
    id: str
    status: Literal["answered", "clarify", "escalated"]
    answer: str
    language: Literal["ar", "en"]
    citations: list[Citation]
    latency_ms: float


class FeedbackRequest(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f-]{36}$")
    helpful: bool
    comment: str = Field(default="", max_length=1000)


def create_app(pipeline=None, settings: Settings | None = None) -> FastAPI:
    """Tests pass a pipeline; the real one is built at startup because it loads a model."""
    settings = settings or get_settings()
    limiter = RateLimiter(settings.musaid_rate_per_minute)
    budget = DailyBudget(settings.musaid_daily_usd)
    feedback_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pipeline = pipeline
        if pipeline is None:
            from musaid.service import build_pipeline

            app.state.pipeline, _ = build_pipeline(settings)
        yield

    app = FastAPI(title="Musaid", version="0.1.0", lifespan=lifespan)

    def client_of(request: Request) -> str:
        # Trust the header only behind our own proxy; otherwise anyone could forge it. The
        # last entry is the one the proxy added.
        if settings.musaid_behind_proxy and (fwd := request.headers.get("x-forwarded-for")):
            return fwd.split(",")[-1].strip()
        return request.client.host if request.client else "unknown"

    def check_rate(request: Request) -> None:
        if not limiter.allow(client_of(request)):
            raise HTTPException(429, "Too many requests. Try again in a minute.")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    # Plain `def`: FastAPI runs it on a worker thread, so a slow model call blocks nobody.
    @app.post("/ask")
    def ask(body: AskRequest, request: Request) -> AskResponse:
        check_rate(request)
        if not budget.left():
            raise HTTPException(503, "The demo reached its daily limit. Try again tomorrow.")
        r = request.app.state.pipeline.ask(body.question.strip(), body.country)
        budget.add(r.cost_usd)
        return AskResponse(
            id=r.id,
            status=PUBLIC_STATUS[r.status],
            answer=r.reply,
            language=r.language,
            citations=[
                Citation(
                    chunk_id=p["chunk_id"],
                    title=p["title"],
                    section=" > ".join(p["section_path"]),
                    passage=p["body"],
                )
                for p in r.passages
            ],
            latency_ms=r.latency_ms,
        )

    @app.post("/feedback", status_code=204)
    def feedback(body: FeedbackRequest, request: Request) -> None:
        check_rate(request)
        record = {
            "id": body.id,
            "helpful": body.helpful,
            "comment": redact(body.comment),
            "created": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        path = Path(settings.musaid_feedback_path)
        with feedback_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

    dist = Path(settings.musaid_frontend_dist)
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app


def __getattr__(name: str):
    """Build `app` when uvicorn asks for it, not when tests import create_app."""
    if name == "app":
        return create_app()
    raise AttributeError(name)
