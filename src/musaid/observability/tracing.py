"""Send one trace per request to Langfuse through its ingestion API.

Everything is redacted first. Sending happens on a background thread and never fails a
request: with no keys, or with Langfuse down, traces are dropped with a warning.
"""

import base64
import json
import logging
import queue
import threading
import urllib.request
import uuid
from datetime import UTC, datetime

from musaid.observability.pii import redact_all

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def build_events(trace: dict) -> list[dict]:
    """Langfuse ingestion events for one request: a trace and one span per pipeline step."""
    trace = redact_all(trace)
    trace_id = trace["id"]
    events = [
        {
            "id": str(uuid.uuid4()),
            "type": "trace-create",
            "timestamp": _now(),
            "body": {
                "id": trace_id,
                "name": "ask",
                "timestamp": trace["started"],
                "input": trace["question"],
                "output": trace["reply"],
                "tags": [trace["language"], trace["status"]],
                "metadata": trace["metadata"],
            },
        }
    ]
    for s in trace["steps"]:
        is_llm = "model" in s
        body = {
            "id": str(uuid.uuid4()),
            "traceId": trace_id,
            "name": s["name"],
            "startTime": s["start"],
            "endTime": s["end"],
            "input": s.get("input"),
            "output": s.get("output"),
            "metadata": s.get("metadata"),
        }
        if is_llm:
            body |= {
                "model": s["model"],
                "usageDetails": {"input": s["input_tokens"], "output": s["output_tokens"]},
                "costDetails": {"total": s["cost_usd"]},
            }
        events.append(
            {
                "id": str(uuid.uuid4()),
                "type": "generation-create" if is_llm else "span-create",
                "timestamp": _now(),
                "body": body,
            }
        )
    return events


class Tracer:
    def __init__(self, host: str, public_key: str, secret_key: str, max_queue: int = 1000):
        self.enabled = bool(public_key and secret_key)
        self.url = f"{host.rstrip('/')}/api/public/ingestion"
        self._auth = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()
        self._queue: queue.Queue[dict] = queue.Queue(maxsize=max_queue)
        if self.enabled:
            threading.Thread(target=self._work, daemon=True, name="langfuse").start()

    def send(self, trace: dict) -> None:
        if not self.enabled:
            return
        try:
            self._queue.put_nowait(trace)
        except queue.Full:
            log.warning("trace dropped: queue is full")

    def flush(self) -> None:
        self._queue.join()

    def _work(self) -> None:
        while True:
            trace = self._queue.get()
            try:
                self._post({"batch": build_events(trace)})
            except Exception as e:  # tracing must never take the service down
                log.warning("trace dropped: %s", type(e).__name__)
            finally:
                self._queue.task_done()

    def _post(self, body: dict) -> None:
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body, ensure_ascii=False).encode(),
            headers={"Authorization": f"Basic {self._auth}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
