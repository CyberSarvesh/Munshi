"""Planner / negotiator LLM. Any OpenAI-compatible endpoint works.

Offline, Munshi falls back to bilingual templates so the demo still runs.
`chat` never raises and never hangs: any failure returns None and callers use the template.
"""
from __future__ import annotations

import logging

from .config import settings

log = logging.getLogger("munshi.llm")

_cache: dict[tuple[str, str, float], str | None] = {}


def available() -> bool:
    return bool(settings.llm_base_url or settings.llm_api_key)


def chat(system: str, user: str, temperature: float = 0.4) -> str | None:
    if not available():
        return None
    key = (system, user, temperature)
    if key in _cache:
        return _cache[key]
    try:
        from openai import OpenAI  # pip install openai
        client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key,
                        timeout=settings.llm_timeout, max_retries=0)
        resp = client.chat.completions.create(
            model=settings.llm_model,
            temperature=temperature,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
        )
        out = (resp.choices[0].message.content or "").strip() or None
    except Exception as e:                       # timeout, auth, network, missing package...
        log.warning("LLM call failed: %s: %s", type(e).__name__, str(e)[:120])
        return None                              # failures are not cached: try again next time
    _cache[key] = out
    return out
