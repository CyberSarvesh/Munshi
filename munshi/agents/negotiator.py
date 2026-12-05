"""Negotiator: understands a debtor's reply and drafts the next message in their language."""
from __future__ import annotations

import re
from datetime import date

from .. import llm, sie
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


def draft(decision: Decision, debtor: Debtor, ctx: dict) -> str:
    if decision.tone in (Tone.PAUSE, Tone.ESCALATE):
        return ""
    system = (
        "You are Munshi, the trusted accountant of a small Indian distributor. Write ONE short WhatsApp "
        f"message in {debtor.language}. Be respectful (use 'ji'), specific about amount and date, never "
        "threatening, never mention police/court/public shaming. Use the relationship notes naturally."
    )
    user = f"Tone: {decision.tone.value}\nWhy: {decision.reason}\nNotes: {decision.evidence}\nFacts: {ctx}"
    out = llm.chat(system, user)
    if out:
        return out.strip()
    table = TEMPLATES_TA if debtor.language == "ta" and decision.tone in TEMPLATES_TA else TEMPLATES
    return table[decision.tone].format(name=debtor.name.split()[0], biz=ctx["biz"],
                                           amt=ctx["amount"], half=ctx["amount"] / 2,
                                           inv=ctx["invoices"], days=ctx["days_overdue"],
                                           last=ctx.get("last_promise") or "jaldi",
                                           ask_date=ctx["ask_date"])
