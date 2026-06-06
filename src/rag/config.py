"""Shared config for the RAG layer: .env loading, SPARQL endpoint, LLM provider resolution.

Provider-agnostic by design — set LLM_PROVIDER (groq|openai|anthropic) or just provide the matching
API key and it auto-detects. Default is Groq (free, fast, OpenAI-compatible).
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_env() -> None:
    """Minimal .env loader (no dependency). KEY=VALUE lines; existing env wins."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()

SPARQL_ENDPOINT = os.environ.get("SPARQL_ENDPOINT", "http://localhost:3030/olympics/sparql")

# (provider -> default model, chat-completions base url). Groq & OpenAI share the OpenAI API shape.
PROVIDERS = {
    "groq":      ("llama-3.3-70b-versatile", "https://api.groq.com/openai/v1"),
    "openai":    ("gpt-4o-mini",             "https://api.openai.com/v1"),
    "anthropic": ("claude-sonnet-4-6",       "https://api.anthropic.com"),
}
KEY_ENV = {"groq": "GROQ_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def resolve_provider() -> str:
    p = os.environ.get("LLM_PROVIDER", "").lower()
    if p in PROVIDERS:
        return p
    for cand in ("groq", "anthropic", "openai"):  # auto-detect by available key
        if os.environ.get(KEY_ENV[cand]):
            return cand
    return "groq"  # default; will error clearly if no key is set
