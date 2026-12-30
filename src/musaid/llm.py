"""Minimal DeepSeek chat client (OpenAI-compatible API, standard library only)."""

import json
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

from musaid.translate.llm import PRICES, is_peak

RETRY_CODES = (429, 500, 502, 503, 504)


class DeepSeekChat:
    """Callable: messages -> (text, usage). Usage has tokens, latency_ms and cost_usd."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.deepseek.com",
        max_tokens: int = 800,
        timeout: float = 60.0,
        retries: int = 4,
    ):
        if not api_key:
            raise RuntimeError("DEEPSEEK_API_KEY is not set (add it to .env).")
        self.api_key, self.model, self.base_url = api_key, model, base_url.rstrip("/")
        self.max_tokens, self.timeout, self.retries = max_tokens, timeout, retries

    def __call__(self, messages: list[dict]) -> tuple[str, dict]:
        body = {
            "model": self.model,
            "messages": messages,
            "thinking": {"type": "disabled"},
            "temperature": 0,
            "max_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
        }
        now = datetime.now(UTC)
        t0 = time.perf_counter()
        data = self._post(body)
        latency = 1000 * (time.perf_counter() - t0)
        u = data.get("usage", {})
        total, hit = u.get("prompt_tokens", 0), u.get("prompt_cache_hit_tokens", 0)
        out = u.get("completion_tokens", 0)
        p = PRICES[self.model]
        usd = hit * p["input_hit"] + (total - hit) * p["input_miss"] + out * p["output"]
        return data["choices"][0]["message"]["content"], {
            "calls": 1,
            "input_tokens": total,
            "cached_input_tokens": hit,
            "output_tokens": out,
            "latency_ms": round(latency, 1),
            "cost_usd": round(usd * (1.0 if is_peak(now) else 0.5) / 1e6, 8),
        }

    def _post(self, body: dict) -> dict:
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        for attempt in range(self.retries + 1):
            last = attempt == self.retries
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read())
            except urllib.error.HTTPError as e:
                if last or e.code not in RETRY_CODES:
                    detail = e.read().decode(errors="replace")[:300]
                    raise RuntimeError(f"DeepSeek API error {e.code}: {detail}") from e
            except (urllib.error.URLError, TimeoutError):
                if last:
                    raise
            time.sleep(2**attempt)
        raise AssertionError("unreachable")
