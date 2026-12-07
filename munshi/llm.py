"""The LLM that words customers' messages (and the Debtor Gym's --llm-personas).

By default it is an SIE-hosted model (settings.draft_model, Gemma), the same SIE deployment as everything else.
Set LLM_BASE_URL / LLM_API_KEY to use an outside OpenAI-compatible endpoint instead.
Offline, Munshi falls back to bilingual templates so the demo still runs.
`chat` never raises and never hangs: any failure returns None and callers use the template.
"""
from __future__ import annotations

import logging
import re
from collections import OrderedDict

from . import sie
from .config import settings

log = logging.getLogger("munshi.llm")

CACHE_SIZE = 500                    # a hosted server must not grow this forever
_cache: OrderedDict[tuple[str, str, str, float], str | None] = OrderedDict()


def _external() -> bool:
    return bool(settings.llm_base_url or settings.llm_api_key)


def backend() -> str:
    """'external', 'sie', or '' when no LLM can answer."""
    if _external():
        return "external"
    return "sie" if sie.mode() == "live" and sie._sie() is not None else ""


def available() -> bool:
    return bool(backend())


def _sie_chat(system: str, user: str, temperature: float) -> str | None:
    msg = sie.chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                   model=settings.draft_model, temperature=temperature, max_tokens=500, timeout=30)
    text = re.sub(r"<think>.*?</think>", "", (msg or {}).get("content") or "", flags=re.S).strip()
    return text or None


def chat(system: str, user: str, temperature: float = 0.4, cache: bool = True) -> str | None:
    """One reply, or None on any failure. `cache=False` asks for a fresh answer every time (for variety)."""
    if not available():
        return None
    where = backend()
    key = (where, system, user, temperature)
    if cache and key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    if where == "sie":
        out = _sie_chat(system, user, temperature)
        if out is None:
            return None                          # not cached: try again next time
        if cache:
            _remember(key, out)
        return out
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
        _remember(key, out)
    return out


def _remember(key: tuple, out: str | None) -> None:
    _cache[key] = out
    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)
