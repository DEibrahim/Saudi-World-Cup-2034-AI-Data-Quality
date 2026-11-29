"""LLM provider abstraction. Credentials come only from environment variables."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class LLMProvider:
    """Minimal interface so tests can inject a deterministic fake."""

    def generate(self, prompt: str) -> str:  # pragma: no cover - abstract
        raise NotImplementedError


class OpenAICompatibleProvider(LLMProvider):
    """Calls any OpenAI-compatible /chat/completions endpoint via stdlib HTTP."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: int = 30,
        temperature: float = 0.1,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature

    def generate(self, prompt: str) -> str:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                    body = json.loads(response.read().decode("utf-8"))
                return body["choices"][0]["message"]["content"]
            except (urllib.error.HTTPError, TimeoutError, OSError) as exc:
                retryable = isinstance(exc, TimeoutError) or (
                    isinstance(exc, urllib.error.HTTPError) and exc.code in {429, 500, 503}
                )
                if not retryable:
                    raise
                last_error = exc
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"LLM unavailable after 3 attempts: {last_error}")


class UnavailableProvider(LLMProvider):
    """Signals that no LLM is configured; callers use an evidence-only fallback."""

    def generate(self, prompt: str) -> str:
        raise RuntimeError("LLM_UNAVAILABLE")


def load_provider(config_path: str | Path = "config/llm.yaml") -> LLMProvider:
    config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    api_key = os.getenv("LLM_API_KEY")
    if not api_key:
        return UnavailableProvider()
    return OpenAICompatibleProvider(
        api_key=api_key,
        base_url=os.getenv("LLM_BASE_URL", config["base_url"]),
        model=os.getenv("LLM_MODEL", config["model"]),
        timeout_seconds=int(config.get("timeout_seconds", 30)),
        temperature=float(config.get("temperature", 0.1)),
    )
