"""Negotiator: understands a debtor's reply and drafts the next message in their language."""
from __future__ import annotations

import logging
import re
import threading
from contextlib import contextmanager
from datetime import date

from .. import events, llm, sie
from ..config import settings
from . import guardian
from ..promises import extract_promise
from ..schemas import Debtor, Decision, Intent, Promise, Tone

# Label descriptions are written to be reranked against the reply (zero-shot).
INTENT_LABELS = {
    Intent.PROMISE_TO_PAY.value: "will pay on a specific day, promise to send money kal friday tareekh tak bhej dunga",
    Intent.PARTIAL_PAYMENT.value: "paying part of the amount now, abhi aadha bhej raha hoon, baaki baad mein",
    Intent.PAID_CLAIM.value: "already paid, money sent, bhej diya, transfer kar diya, check karo",
    Intent.DISPUTE.value: "goods were damaged, wrong rate, short supply, maal kharab tha, bill galat hai, return",
    Intent.HARDSHIP.value: "family emergency, illness, death, hospital, flood, genuine hardship, ghar mein problem",
    Intent.EXCUSE.value: "vague delay, market slow hai, dekhte hain, thoda time do, abhi nahi ho payega",
    Intent.NEW_ORDER.value: "wants to order more goods, naya maal bhejo, order dena hai, stock chahiye",
}


# Safety first: grief and illness must never be read as stalling, so these words
# win over the model. Missing a hardship case is worse than a false alarm.
HARDSHIP_RE = re.compile(
    r"tabiyat|bimaar|beemar|hospital|aspatal|operation|icu|accident|guzar|nidhan|"
    r"passed away|death|expired|sick|\bill\b|illness|funeral|shok", re.I)


def classify_reply(text: str) -> Intent:
    if HARDSHIP_RE.search(text):
        return Intent.HARDSHIP
    label, _ = sie.classify(text, INTENT_LABELS)
    return Intent(label)


def capture_promise(debtor: Debtor, text: str, today: date) -> Promise | None:
    return extract_promise(debtor.id, text, today)


TEMPLATES = {
    Tone.WARM: "Namaste {name} ji 🙏 {biz} se. Ummeed hai sab badhiya hai. ₹{amt:,.0f} ka hisaab pending hai "
               "({inv}). Jab suvidha ho, bata dijiye kab tak ho payega?",
    Tone.FIRM: "Namaste {name} ji. ₹{amt:,.0f} ({inv}) {days} din se pending hai. Pichli baar {last} bola tha. "
               "Kya {ask_date} tak clear ho jayega? Confirm kar dijiye 🙏",
    Tone.PLAN: "{name} ji, samajh sakte hain market tight hai. Ek kaam karte hain: ₹{half:,.0f} is hafte aur "
               "baaki ₹{half:,.0f} 15 din mein. Chalega?",
    Tone.FORMAL: "Dear {name} ji, as per the MSMED Act 2006, payment to a registered micro/small supplier is due "
                 "within 45 days of acceptance. Invoice {inv} (₹{amt:,.0f}) is now {days} days old. We value our "
                 "relationship and request settlement by {ask_date}. — {biz}",
}


# Tamil fallbacks (script is Tamil, business words stay as in daily use). Have a native speaker review.
TEMPLATES_TA = {
    Tone.WARM: "வணக்கம் {name} ji 🙏 {biz} இலிருந்து. உங்கள் ₹{amt:,.0f} பாக்கி ({inv}) உள்ளது. "
               "வசதிப்படும்போது எப்போது தர முடியும் என்று சொல்லுங்கள்?",
    Tone.FIRM: "வணக்கம் {name} ji. ₹{amt:,.0f} ({inv}) {days} நாட்களாக பாக்கி உள்ளது. "
               "{ask_date} க்குள் செலுத்த முடியுமா? தயவுசெய்து உறுதி செய்யுங்கள் 🙏",
    Tone.PLAN: "{name} ji, வணக்கம். உங்கள் ₹{amt:,.0f} பாக்கி ({inv}) உள்ளது. "
               "இந்த வாரம் ₹{half:,.0f}, மீதி ₹{half:,.0f} 15 நாட்களில் செலுத்த முடியுமா?",
}


# Marathi fallbacks (Devanagari). NEEDS NATIVE REVIEW before real use, like the Tamil ones.
# No FORMAL entry on purpose: the legal notice stays in English for every debtor.
TEMPLATES_MR = {
    Tone.WARM: "नमस्कार {name} जी 🙏 {biz} कडून. तुमचे ₹{amt:,.0f} चे बिल ({inv}) बाकी आहे. "
               "सोयीनुसार कधीपर्यंत देता येईल ते कळवा?",
    Tone.FIRM: "नमस्कार {name} जी. ₹{amt:,.0f} ({inv}) {days} दिवसांपासून बाकी आहे. "
               "{ask_date} पर्यंत देता येईल का? कृपया कळवा 🙏",
    Tone.PLAN: "{name} जी, नमस्कार. तुमचे ₹{amt:,.0f} ({inv}) बाकी आहे. या आठवड्यात ₹{half:,.0f} "
               "आणि उरलेले ₹{half:,.0f} 15 दिवसांत देता येतील का?",
}

# One entry per language: adding a language means adding one dict here.
# Languages without an entry (hinglish, hi) use TEMPLATES, and so does any tone a table lacks.
TEMPLATES_BY_LANGUAGE = {"ta": TEMPLATES_TA, "mr": TEMPLATES_MR}

LANGUAGE_NAMES = {
    "hinglish": "Hinglish (Hindi written in Roman letters, the way shopkeepers type on WhatsApp)",
    "hi": "Hindi in Devanagari script",
    "mr": "Marathi in Devanagari script",
    "ta": "Tamil in Tamil script",
}

log = logging.getLogger("munshi.negotiator")
_templates_only = threading.local()


@contextmanager
def templates_only():
    """Force template drafts in this thread. The Debtor Gym uses it: deterministic and free."""
    prev = getattr(_templates_only, "on", False)
    _templates_only.on = True
    try:
        yield
    finally:
        _templates_only.on = prev


def llm_enabled() -> bool:
    return (not getattr(_templates_only, "on", False)) and settings.llm_drafts and llm.available()


_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _amount_tokens(text: str, invoice_ids: list[str]) -> list[float]:
    """Numbers in `text` that look like rupee amounts. Invoice ids and years are not amounts."""
    for i in invoice_ids:
        text = re.sub(re.escape(i), " ", text, flags=re.I)
    out = []
    for m in _NUM_RE.finditer(text):
        val = float(m.group().rstrip(",").replace(",", ""))
        before = text[max(0, m.start() - 4):m.start()].lower()
        after = text[m.end():m.end() + 2]
        marked = "₹" in before or "rs" in before or "inr" in before or after.startswith("/-")
        if marked or (val >= 1000 and not 1900 <= val <= 2100):
            out.append(val)
    return out


def check_draft(text: str, tone: Tone, ctx: dict) -> str | None:
    """Why an LLM draft must not be used, or None when it is safe. Facts come from the ledger, not the model."""
    if not text or len(text) > 700:
        return "empty or too long"
    ids = [i.strip() for i in str(ctx.get("invoices", "")).split(",") if i.strip()]
    missing = [i for i in ids if i.lower() not in text.lower()]
    if missing:
        return f"missing invoice id {missing[0]}"
    amount = float(ctx["amount"])
    allowed = {round(amount, 2)} | ({round(amount / 2, 2)} if tone == Tone.PLAN else set())
    found = {round(v, 2) for v in _amount_tokens(text, ids)}
    if round(amount, 2) not in found and not (tone == Tone.PLAN and found & allowed):
        return "amount missing"
    stray = found - allowed
    if stray:
        return f"unexpected amount {sorted(stray)[0]:,.0f}"
    res = guardian.check(text, tone)
    if not res.ok:
        return "guardian: " + ", ".join(res.violations)
    return None


def _template(decision: Decision, debtor: Debtor, ctx: dict) -> str:
    table = TEMPLATES_BY_LANGUAGE.get(debtor.language, {})
    tpl = table.get(decision.tone) or TEMPLATES[decision.tone]
    return tpl.format(name=debtor.name.split()[0], biz=ctx["biz"],
                      amt=ctx["amount"], half=ctx["amount"] / 2,
                      inv=ctx["invoices"], days=ctx["days_overdue"],
                      last=ctx.get("last_promise") or "jaldi",
                      ask_date=ctx["ask_date"])


def _llm_draft(decision: Decision, debtor: Debtor, ctx: dict) -> str | None:
    lang = LANGUAGE_NAMES.get(debtor.language, debtor.language)
    system = (
        "You are Munshi, the trusted accountant of a small Indian distributor. Write ONE short WhatsApp "
        f"message in {lang}. Be respectful (use 'ji'). Use ASCII digits for numbers. "
        f"State exactly this amount: ₹{ctx['amount']:,.0f}, and these invoice ids: {ctx['invoices']}. "
        "Do not mention any other amount. "
        f"If you ask for a date, use {ctx['ask_date']}. Never threaten. Never mention police, court, "
        "family members, neighbours or public shaming. Use the relationship notes only to be kinder. "
        "Reply with the message text only."
    )
    user = (f"Tone: {decision.tone.value}\nWhy: {decision.reason}\nNotes: {decision.evidence}\n"
            f"Facts: {ctx}")
    return llm.chat(system, user)


def draft(decision: Decision, debtor: Debtor, ctx: dict) -> str:
    if decision.tone in (Tone.PAUSE, Tone.ESCALATE):
        return ""
    # The legal notice is never written by a model. Everything else may be, but is fact-checked.
    if decision.tone != Tone.FORMAL and llm_enabled():
        out = _llm_draft(decision, debtor, ctx)
        if out:
            out = out.strip()
            why = check_draft(out, decision.tone, ctx)
            if why is None:
                events.emit("draft", source="llm", debtor=debtor.id)
                return out
            log.warning("LLM draft for %s rejected (%s); using template", debtor.id, why)
            events.emit("draft", source="template", debtor=debtor.id, reason=why)
        else:
            events.emit("draft", source="template", debtor=debtor.id, reason="llm unavailable")
    return _template(decision, debtor, ctx)
