"""Promise Ledger: turns Hinglish commitments into dated promises and scores reliability.

"Friday tak bhej dunga", "kal pakka", "15 tareekh ko", "Diwali ke baad" ...
Each becomes a Promise with a due date. Every debtor gets a Promise Reliability
Score (PRS) = how often they keep their word, weighted towards recent promises.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .schemas import Promise

WEEKDAYS = {
    # English / Hinglish / Hindi
    "monday": 0, "somvaar": 0, "somvar": 0, "सोमवार": 0,
    "tuesday": 1, "mangalvaar": 1, "mangalvar": 1, "मंगलवार": 1,
    "wednesday": 2, "budhvaar": 2, "budhvar": 2, "बुधवार": 2,
    "thursday": 3, "guruvaar": 3, "guruvar": 3, "गुरुवार": 3,
    "friday": 4, "shukravaar": 4, "shukravar": 4, "शुक्रवार": 4,
    "saturday": 5, "shanivaar": 5, "shanivar": 5, "शनिवार": 5,
    "sunday": 6, "ravivaar": 6, "ravivar": 6, "रविवार": 6,
}

RELATIVE = {
    "aaj": 0, "today": 0, "आज": 0,
    "kal": 1, "tomorrow": 1, "कल": 1,
    "parso": 2, "परसों": 2,
    "agle hafte": 7, "next week": 7, "अगले हफ्ते": 7,
    "mahine ke end": None,  # handled below
}

# Festivals the owner's calendar knows about (extend per region / year)
FESTIVALS_2026 = {
    "diwali": date(2026, 11, 8),
    "holi": date(2027, 3, 22),
    "eid": date(2027, 3, 10),
    "pongal": date(2027, 1, 14),
}


def parse_due_date(text: str, today: date) -> date | None:
    t = text.lower()

    m = re.search(r"\b(\d{1,2})\s*(?:tareekh|tarikh|tarik|th|st|nd|rd|तारीख)\b", t)
    if m:
        day = int(m.group(1))
        candidate = today.replace(day=min(day, 28)) if day > 28 else today.replace(day=day)
        if candidate < today:  # next month
            month = today.month % 12 + 1
            year = today.year + (today.month == 12)
            candidate = candidate.replace(year=year, month=month)
        return candidate

    if "mahine ke end" in t or "month end" in t or "महीने के अंत" in t:
        nxt = (today.replace(day=28) + timedelta(days=4))
        return nxt - timedelta(days=nxt.day)

    for word, offset in RELATIVE.items():
        if offset is not None and re.search(rf"(?<!\w){re.escape(word)}(?!\w)", t):
            return today + timedelta(days=offset)

    for word, wd in WEEKDAYS.items():
        if word in t:
            delta = (wd - today.weekday()) % 7 or 7
            return today + timedelta(days=delta)

    for fest, d in FESTIVALS_2026.items():
        if fest in t and ("baad" in t or "after" in t):
            return d + timedelta(days=7)

    return None


def parse_amount(text: str) -> float | None:
    m = re.search(r"(?:rs\.?|₹|inr)?\s?(\d[\d,]*(?:\.\d+)?)\s?(k|hazaar|hazar|हज़ार|lakh|लाख)?",
                  text.lower())
    if not m or not m.group(1):
        return None
    val = float(m.group(1).replace(",", ""))
    unit = m.group(2) or ""
    if unit in ("k", "hazaar", "hazar", "हज़ार"):
        val *= 1_000
    elif unit in ("lakh", "लाख"):
        val *= 1_00_000
    return val if val >= 100 else None  # ignore stray small numbers like dates


def extract_promise(debtor_id: str, text: str, today: date) -> Promise | None:
    due = parse_due_date(text, today)
    if not due:
        return None
    return Promise(debtor_id=debtor_id, amount=parse_amount(text), due_on=due,
                   made_on=today, source_text=text)


def reliability_score(promises: list[Promise], half_life: int = 3) -> float:
    """Recency-weighted share of closed promises that were kept. 0.5 if no history."""
    closed = [p for p in promises if p.kept is not None]
    if not closed:
        return 0.5
    closed.sort(key=lambda p: p.made_on, reverse=True)
    num = den = 0.0
    for i, p in enumerate(closed):
        w = 0.5 ** (i / half_life)
        num += w * (1.0 if p.kept else 0.0)
        den += w
    return round(num / den, 2)
