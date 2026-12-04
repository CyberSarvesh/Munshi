"""Planner / negotiator LLM. Any OpenAI-compatible endpoint works.

Offline, Munshi falls back to bilingual templates so the demo still runs.
"""
from __future__ import annotations

from .config import settings


def chat(system: str, user: str, temperature: float = 0.4) -> str | None:
    if not settings.llm_base_url and not settings.llm_api_key:
        return None
    from openai import OpenAI  # pip install openai
    client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)
    resp = client.chat.completions.create(
        model=settings.llm_model,
        temperature=temperature,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
    )
    return resp.choices[0].message.content
