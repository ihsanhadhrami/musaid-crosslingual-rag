import json

import pytest
from fastapi.testclient import TestClient

from musaid.api.app import create_app
from musaid.api.limits import DailyBudget, RateLimiter
from musaid.config import Settings
from musaid.observability.pii import redact
from musaid.observability.tracing import build_events
from musaid.service import Pipeline
from musaid.translate.llm import Translation


def chunk(cid="kb-0001#c0", text="A transfer costs SAR 20.", countries=("SA", "AE", "EG")):
    return {
        "chunk_id": cid, "text": text, "body": text, "title": "Fees", "section_path": ["Transfers"],
        "countries": list(countries), "superseded_by": None,
    }  # fmt: skip


def translation(text):
    return Translation(text, "how much is a transfer", "deepseek-flash", "v1", 100, 0, 10, 5.0,
                       "2026-12-30T12:00:00+00:00")  # fmt: skip


def make(reply=None, translate=translation, chat=None, traces=None):
    seen = []

    def search(text, k):
        seen.append(text)
        return {"kb-0001#c0": 0.9}

    def default_chat(messages):
        out = reply or {"action": "answer", "reply": "SAR 20.", "citations": ["kb-0001#c0"]}
        return json.dumps(out), {"calls": 1, "cost_usd": 0.001}

    p = Pipeline([chunk()], search, translate, chat or default_chat, model="m",
                 on_trace=(traces.append if traces is not None else lambda t: None))  # fmt: skip
    return p, seen


def client(pipeline, tmp_path, **kw):
    s = Settings(_env_file=None, musaid_feedback_path=str(tmp_path / "f.jsonl"),
                 musaid_frontend_dist=str(tmp_path / "none"), **kw)  # fmt: skip
    return TestClient(create_app(pipeline, s))


def boom(*_):
    raise TimeoutError


def test_ask_answers_with_the_english_passage(tmp_path):
    with client(make()[0], tmp_path) as c:
        r = c.post("/ask", json={"question": "How much is a transfer?"}).json()
    assert (r["status"], r["language"]) == ("answered", "en")
    assert r["citations"][0]["passage"] == "A transfer costs SAR 20."


def test_english_skips_translation_and_arabic_is_cached():
    calls = []
    p, seen = make(translate=lambda t: calls.append(t) or translation(t))
    p.ask("How much is a transfer?")
    assert calls == []
    p.ask("كم رسوم التحويل؟")
    p.ask("كم رسوم التحويل؟")
    assert len(calls) == 1
    assert seen[-1] == "how much is a transfer"


def test_translation_failure_searches_with_the_original_text():
    p, seen = make(translate=boom)
    r = p.ask("كم رسوم التحويل؟")
    assert seen == ["كم رسوم التحويل؟"]
    assert r.degraded == ["translation"]


def test_generation_failure_escalates_with_passages():
    p, _ = make(chat=boom)
    r = p.ask("How much is a transfer?")
    assert (r.status, r.degraded) == ("escalate", ["generation"])
    assert r.passages[0]["chunk_id"] == "kb-0001#c0"


def test_validation_rate_limit_and_budget(tmp_path):
    with client(make()[0], tmp_path, musaid_rate_per_minute=2) as c:
        assert c.post("/ask", json={"question": "x" * 1001}).status_code == 422
        assert c.post("/ask", json={"question": "hi there", "country": "US"}).status_code == 422
        codes = [c.post("/ask", json={"question": "hi there"}).status_code for _ in range(3)]
        assert codes == [200, 200, 429]
    with client(make()[0], tmp_path, musaid_daily_usd=0.0005) as c:
        codes = [c.post("/ask", json={"question": "hi there"}).status_code for _ in range(2)]
        assert codes == [200, 503]


def test_forwarded_header_is_ignored_unless_behind_proxy(tmp_path):
    def codes(**kw):
        with client(make()[0], tmp_path, musaid_rate_per_minute=1, **kw) as c:
            return [
                c.post("/ask", json={"question": "hi there"},
                       headers={"x-forwarded-for": f"9.9.9.9, {i}.1.1.1"}).status_code
                for i in (1, 2)
            ]  # fmt: skip

    assert codes() == [200, 429]
    assert codes(musaid_behind_proxy=True) == [200, 200]


def test_feedback_is_stored_redacted(tmp_path):
    with client(make()[0], tmp_path) as c:
        body = {"id": "0" * 36, "helpful": False, "comment": "mail me at a.b@example.com"}
        assert c.post("/feedback", json=body).status_code == 204
        assert c.post("/feedback", json={**body, "id": "../x"}).status_code == 422
        assert c.get("/health").json() == {"status": "ok"}
    assert "[EMAIL]" in (tmp_path / "f.jsonl").read_text(encoding="utf-8")


def test_limiter_window_and_budget_reset():
    now = [0.0]
    limiter = RateLimiter(1, clock=lambda: now[0])
    assert limiter.allow("a") and not limiter.allow("a") and limiter.allow("b")
    now[0] = 61
    assert limiter.allow("a")
    day = [1]
    b = DailyBudget(1.0, today=lambda: day[0])
    b.add(2)
    assert not b.left()
    day[0] = 2
    assert b.left()


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("write to a.b+c@mail.example.com now", "EMAIL"),
        ("SA03 8000 0000 6080 1016 7519", "IBAN"),
        ("AE070331234567890123456", "IBAN"),
        ("EG380019000500000000263180002", "IBAN"),
        ("784-1990-1234567-1", "EMIRATES_ID"),
        ("card 4111 1111 1111 1111", "CARD"),
        ("+966 50 123 4567", "PHONE"),
        ("00971501234567", "PHONE"),
        ("رقمي 0501234567", "PHONE"),
        ("رقمي ٠١٠١٢٣٤٥٦٧٨", "PHONE"),
        ("هويتي 1012345678", "NATIONAL_ID"),
        ("29001011234567", "NATIONAL_ID"),
    ],
)
def test_redact(text, label):
    out = redact(text)
    assert f"[{label}]" in out
    assert not any(ch.isdigit() for ch in out)


def test_redact_keeps_amounts_and_dates():
    text = "SAR 20,000 in 45 calendar days, since 2025-01-01, ١٢٠٠ درهم, transfer of 100000"
    assert redact(text) == text


def test_trace_has_steps_and_no_personal_data():
    traces = []
    p, _ = make(traces=traces)
    p.ask("رقمي 0501234567 كم رسوم التحويل؟")
    events = build_events(traces[0])
    assert [e["body"]["name"] for e in events] == ["ask", "translate", "retrieve", "generate"]
    assert "0501234567" not in json.dumps(events, ensure_ascii=False)
