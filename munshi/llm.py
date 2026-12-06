"""Planner / negotiator LLM. Any OpenAI-compatible endpoint works.

Offline, Munshi falls back to bilingual templates so the demo still runs.
`chat` never raises and never hangs: any failure returns None and callers use the template.
"""
from __future__ import annotations

import logging
from collections import OrderedDict

from .config import settings

log = logging.getLogger("munshi.llm")

CACHE_SIZE = 500                    # a hosted server must not grow this forever
_cache: OrderedDict[tuple[str, str, float], str | None] = OrderedDict()


def available() -> bool:
    return bool(settings.llm_base_url or settings.llm_api_key)


def chat(system: str, user: str, temperature: float = 0.4, cache: bool = True) -> str | None:
    """One reply, or None on any failure. `cache=False` asks for a fresh answer every time (for variety)."""
    if not available():
        return None
    key = (system, user, temperature)
    if cache and key in _cache:
        _cache.move_to_end(key)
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
    if cache:
        _cache[key] = out
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return out
