"""The demo's "SIE vs offline" panel: read one reply twice, with SIE and with the local stand-ins.

Nothing in a session changes. The offline read runs with `sie.local_only()`, which affects this thread only,
so other visitors keep SIE while one of them compares.
"""
from __future__ import annotations

from .. import events, facts, sie
from ..agents import negotiator

# Held-out replies (data/replies_holdout.csv, never tuned on) with their true intent.
# Five where SIE is right and offline is wrong, and one SIE gets wrong: the panel must not oversell.
SAMPLES = [
    {"text": "मैं सोमवार को पूरी रकम ट्रांसफर करवा दूँगा", "lang": "Hindi", "truth": "promise_to_pay"},
    {"text": "पुढच्या बुधवारी पैसे पाठवून देतो", "lang": "Marathi", "truth": "promise_to_pay"},
    {"text": "எனக்கு வந்த பொருள் தரம் குறைவு, பில்லை மாற்றுங்கள்", "lang": "Tamil", "truth": "dispute"},
    {"text": "आईला कॅन्सर झालाय, उपचारांचा खर्च खूप आहे", "lang": "Marathi", "truth": "hardship"},
    {"text": "ye bill sahi nahi hai, aapne do baar charge kiya hai", "lang": "Hinglish", "truth": "dispute"},
    {"text": "पैसे कल ही आपके खाते में डाल दिए थे", "lang": "Hindi", "truth": "paid_claim", "miss": True},
]

# python -m munshi.eval_intents --file data/replies_holdout.csv (6 Dec 2026). Keep in step with the README.
HELD_OUT = {"n": 48, "sie": 0.771, "offline": 0.646,
            "by_language": {"Hindi": (0.86, 0.57), "Marathi": (0.57, 0.43), "Tamil": (0.57, 0.43)}}


def _how(text: str) -> str:
    if negotiator.HARDSHIP_RE.search(text):
        return "safety rule"          # grief and illness words win before any model
    if negotiator.is_order(text):
        return "order rule"
    return "model"


def _read(text: str) -> dict:
    intent, score = negotiator.classify_scored(text)
    f = facts.read(text)
    return {"intent": intent.value, "score": round(score, 3), "how": _how(text), "facts": f.summary()}


def compare(text: str) -> dict:
    text = text.strip()[:500]
    live = sie.is_live()
    out = {"text": text, "live": live, "sie": None, "offline": None, "held_out": HELD_OUT}
    if not text:
        return out
    if live:
        out["sie"] = _read(text)
    with sie.local_only(), events.muted():           # the offline read is not an SIE call: keep it out of the log
        out["offline"] = _read(text)
    truth = next((s["truth"] for s in SAMPLES if s["text"] == text), None)
    if truth:
        out["truth"] = truth
    return out

