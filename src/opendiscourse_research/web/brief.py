"""Optional, provider-neutral AI Research Brief generator over verified warehouse JSON.

Reads ONLY the verified dossier or search JSON returned by PostgreSQL and calls
any OpenAI-compatible ``/chat/completions`` endpoint configured via environment
variables:

- ``OPENDISCOURSE_AI_BASE_URL`` (e.g. ``http://127.0.0.1:11434/v1`` for Ollama,
  ``https://api.openai.com/v1``, ``https://openrouter.ai/api/v1``)
- ``OPENDISCOURSE_AI_MODEL`` (e.g. ``llama3.1``, ``gpt-4o-mini``, ``gemini-2.5-flash``)
- ``OPENDISCOURSE_AI_API_KEY`` (optional for local Ollama/vLLM; required for hosted APIs)

When unconfigured, the module degrades cleanly to ``{"configured": false}`` so
OpenDiscourse works 100% offline with zero AI keys.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import httpx

SYSTEM_PROMPT = """You are an investigative research assistant summarizing verified U.S. public-policy records from the OpenDiscourse PostgreSQL warehouse.

Strict rules you MUST obey:
1. Base every single factual statement ONLY on the JSON evidence provided below. Never invent facts, dates, vote outcomes, or dollar totals.
2. NEVER use verdict or accusation labels such as "bribed", "corrupt", "insider trading", "bought", or "lie". NEVER invent an opaque single score or grade.
3. Always keep PAC direct contributions (FEC 24K/24Z) separate from independent expenditures supporting (24E) and independent expenditures opposing (24A). Never add opposing spending to a politician's receipts.
4. Cite sources inline with numbered links like [1], [2] and include a "Sources" section at the bottom listing the exact primary-source URLs from the JSON.
5. Explicitly note any data gaps listed in `coverage_notes`.
6. Keep the brief concise, structured with clear headings, and plain-English so any citizen can read it."""


@dataclass(frozen=True)
class AIConfig:
    """Provider-neutral OpenAI-compatible endpoint settings."""

    base_url: str | None
    model: str | None
    api_key: str | None
    timeout_seconds: float = 45.0

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)


def load_ai_config() -> AIConfig:
    """Read optional AI settings from environment variables."""
    base_url = (os.environ.get("OPENDISCOURSE_AI_BASE_URL") or "").strip() or None
    model = (os.environ.get("OPENDISCOURSE_AI_MODEL") or "").strip() or None
    api_key = (os.environ.get("OPENDISCOURSE_AI_API_KEY") or "").strip() or None
    timeout_raw = (os.environ.get("OPENDISCOURSE_AI_TIMEOUT") or "45").strip()
    try:
        timeout = max(5.0, min(float(timeout_raw), 180.0))
    except ValueError:
        timeout = 45.0
    return AIConfig(
        base_url=base_url,
        model=model,
        api_key=api_key,
        timeout_seconds=timeout,
    )


def ai_status(config: AIConfig | None = None) -> dict[str, Any]:
    """Return non-sensitive AI configuration status for the web UI."""
    cfg = config or load_ai_config()
    return {
        "configured": cfg.configured,
        "model": cfg.model if cfg.configured else None,
        "base_url": cfg.base_url if cfg.configured else None,
        "setup_hint": (
            "Set OPENDISCOURSE_AI_BASE_URL and OPENDISCOURSE_AI_MODEL "
            "(plus OPENDISCOURSE_AI_API_KEY for hosted APIs) to enable cited AI briefs. "
            "Works with local Ollama (http://127.0.0.1:11434/v1), vLLM, OpenAI, Gemini, or OpenRouter."
        ),
    }


def _collect_source_urls(payload: dict[str, Any], limit: int = 25) -> list[str]:
    """Extract unique primary-source URLs from a dossier payload for citation grounding."""
    urls: list[str] = []
    seen: set[str] = set()

    def _walk(node: Any) -> None:
        if len(urls) >= limit:
            return
        if isinstance(node, dict):
            url = node.get("canonical_url")
            if isinstance(url, str) and url.startswith(("http://", "https://")) and url not in seen:
                seen.add(url)
                urls.append(url)
            for value in node.values():
                _walk(value)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(payload)
    return urls


def generate_brief(
    subject_kind: str,
    evidence: dict[str, Any],
    *,
    question: str | None = None,
    config: AIConfig | None = None,
    http_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Generate a cited markdown research brief over verified warehouse JSON."""
    cfg = config or load_ai_config()
    if not cfg.configured:
        return {
            **ai_status(cfg),
            "markdown": None,
            "sources": _collect_source_urls(evidence),
            "message": "AI briefs are optional and currently unconfigured. All structured warehouse data remains available offline.",
        }

    # Trim payload to keep prompt size bounded while preserving key evidence.
    compact_json = json.dumps(evidence, default=str)[:28000]
    sources = _collect_source_urls(evidence)
    user_prompt = (
        f"Subject type: {subject_kind}\n"
        + (f"Specific researcher question: {question.strip()}\n" if question and question.strip() else "")
        + f"\nVerified OpenDiscourse warehouse JSON:\n```json\n{compact_json}\n```"
    )

    endpoint = f"{cfg.base_url.rstrip('/')}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"

    request_body = {
        "model": cfg.model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=cfg.timeout_seconds)
    try:
        response = client.post(endpoint, headers=headers, json=request_body)
        response.raise_for_status()
        data = response.json()
    finally:
        if owns_client:
            client.close()

    choices = data.get("choices") or []
    markdown = ""
    if choices and isinstance(choices[0], dict):
        message = choices[0].get("message") or {}
        markdown = str(message.get("content") or "").strip()

    return {
        "configured": True,
        "model": cfg.model,
        "markdown": markdown,
        "sources": sources,
    }
