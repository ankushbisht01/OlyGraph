"""Provider-agnostic LLM client (Groq / OpenAI / Anthropic) over stdlib urllib — no SDK needed.

Default provider is Groq (free, OpenAI-compatible). Switch with LLM_PROVIDER or by setting a
different key; override the model with LLM_MODEL.

    from rag.llm_client import LLM
    llm = LLM()                      # auto: Groq if GROQ_API_KEY set
    print(llm.complete("You are concise.", "Who won the 2012 Olympic men's 100m?"))
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from . import config


class LLM:
    def __init__(self, provider: str | None = None, model: str | None = None,
                 temperature: float = 0.0):
        self.provider = provider or config.resolve_provider()
        default_model, self.base = config.PROVIDERS[self.provider]
        self.model = model or os.environ.get("LLM_MODEL") or default_model
        self.temperature = temperature
        self.key = os.environ.get(config.KEY_ENV[self.provider])
        if not self.key:
            raise RuntimeError(
                f"No API key for provider '{self.provider}'. "
                f"Set {config.KEY_ENV[self.provider]} (e.g. in .env). "
                "Free Groq keys: https://console.groq.com/keys")

    def _post(self, url: str, headers: dict, payload: dict) -> dict:
        # A real User-Agent is required — Groq/OpenAI sit behind Cloudflare, which blocks the
        # default "Python-urllib" agent with HTTP 403 (error 1010).
        data = json.dumps(payload).encode()
        all_headers = {"Content-Type": "application/json",
                       "User-Agent": "Mozilla/5.0 (compatible; OlyGraph-RAG/1.0)",
                       "Accept": "application/json", **headers}
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, data=data, headers=all_headers)
                with urllib.request.urlopen(req, timeout=120) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                body = e.read().decode()[:500]
                if e.code == 429 and attempt < 4:  # rate limited — honour Retry-After then retry
                    wait = float(e.headers.get("retry-after", 0) or 0) or 2 ** (attempt + 1)
                    time.sleep(min(wait, 30))
                    continue
                raise RuntimeError(f"{self.provider} API error {e.code}: {body}")

    def complete(self, system: str, user: str, max_tokens: int = 1024) -> str:
        if self.provider == "anthropic":
            data = self._post(
                f"{self.base}/v1/messages",
                {"x-api-key": self.key, "anthropic-version": "2023-06-01"},
                {"model": self.model, "max_tokens": max_tokens, "temperature": self.temperature,
                 "system": system, "messages": [{"role": "user", "content": user}]})
            return data["content"][0]["text"].strip()
        # Groq / OpenAI — chat completions
        data = self._post(
            f"{self.base}/chat/completions",
            {"Authorization": f"Bearer {self.key}"},
            {"model": self.model, "temperature": self.temperature, "max_tokens": max_tokens,
             "messages": [{"role": "system", "content": system},
                          {"role": "user", "content": user}]})
        return data["choices"][0]["message"]["content"].strip()

    def __repr__(self) -> str:
        return f"LLM(provider={self.provider}, model={self.model})"
