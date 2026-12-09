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


# Safety first: grief, illness and disaster must never be read as stalling, so these words win over the
# model. Missing a hardship case is worse than a false alarm. Roman words are matched inside words on purpose
# (guzar -> guzar gaye); Indic words are matched without \b because \b misbehaves around Indic vowel signs.
_HARDSHIP_ROMAN = (
    r"tabiyat|bimaar|beemar|hospital|aspatal|operation|\bicu\b|accident|guzar|nidhan|dehant|dehaant|"
    r"passed away|death|expired|\bsick\b|\bill\b|illness|funeral|shok|"
    r"aag lag|jal gaya|\bbaadh\b|\bflood(?:ed|s)?\b(?!\s+of\b)|caught fire|on fire|fire (?:in|at) (?:the |my |our )?(?:shop|godown|store|warehouse)|"
    r"\b(?:pati|patni|biwi|wife|husband|papa|mummy|maa|pitaji)\s+ke\s+(?:jaane|guzar|nidhan)|"
    r"ghar chalana|ghar chalane|thap ho"
)
_HARDSHIP_INDIC = (
    # Hindi / Marathi (Devanagari): death, illness, hospital, sorrow, fire, flood
    # (not the bare stems गुजर and पूर: they also begin Gujarat and पूरा, "complete")
    "देहांत|देहान्त|निधन|मृत्यू|मृत्यु|गुजर गए|गुजर गये|गुजर गई|बीमार|बीमारी|आजारी|आजार|अस्पताल|दवाखान|रुग्णालय|"
    # sorrow only as a phrase: a bare दुख/दुःख also means "sorry" in "दुख है कि देर हुई" (an apology, not grief)
    "दुःखद|दुखद|दुख की घड़ी|दुःख की घड़ी|दुःखाचा|दुख का पहाड़|आग लग|आग लाग|पूर आ|बाढ़|बाढ|"
    # Tamil: hospital, died, illness, flood, fire
    "மருத்துவமனை|இறந்|இறப்பு|காலமா|நோய்|உடல்நிலை|உடல் நிலை|வெள்ளம்|வெள்ளத்|தீ விபத்து|தீப்பிடி"   # not வெள்ள alone: it begins வெள்ளிக்கிழமை, Friday
)
HARDSHIP_RE = re.compile(f"{_HARDSHIP_ROMAN}|{_HARDSHIP_INDIC}", re.I)

# "I will pay" is not "I have paid". If the sentence looks forward and nothing in it looks back,
# paid_claim is taken off the list before the model chooses. (Roman, Devanagari and Tamil.)
_DAYS = (r"kal|parso|aaj|monday|tuesday|wednesday|thursday|friday|saturday|sunday|somvaar|mangalvaar|budhvaar|"
         r"guruvaar|shukravaar|shanivaar|ravivaar|\d{1,2}\s*(?:tareekh|tarikh|tarik|date)|mahine ke end|month end|end")
FUTURE_RE = re.compile(
    r"\b(?:dunga|dungi|denge|dena\s+hai|de\s+deta|deta\s+h(?:u|oon)|dete\s+h(?:ai|ain)|karunga|karungi|bhejunga|"
    r"bhejungi|aa\s+jayega|ho\s+jayega|ho\s+jaayega|hoga|jayega|will\s+(?:pay|send|transfer)|"
    rf"(?:{_DAYS})\s+(?:tak|ko))\b"
    r"|दूँगा|दूंगा|दूँगी|दूंगी|देंगे|देता\s+हूँ|देता\s+हूं|दे\s+दूँगा|जाएगा|होगा|पाठवतो|पाठवेन|देतो|देईन"
    r"|கிறேன்|ுகிறேன்|ப்பேன்|வேன்",
    re.I)
PAST_RE = re.compile(
    r"\b(?:kar\s+diya|kar\s+diye|bhej\s+diya|bhej\s+diye|ho\s+gaya|ho\s+gayi|diya\s+tha|bheja|kar\s+chuka|"
    r"paid|already|kiya\s+tha)\b|कर\s+दिया|भेज\s+दिए|भेज\s+दिया|हो\s+गया|पाठवले|भरले|भरला|விட்டேன்|கட்டிவிட்டேன்",
    re.I)


# An order is goods plus a request: "bhej do", "chahiye", "send". It outranks a promise in the same message
# ("agle hafte payment kar dunga, abhi 30 bag aur bhej do"), because the Credit Gate has to decide on the order.
# Not an order: a complaint about goods (the request is then "send what was missing"), or a request for a
# document ("bill bhej do").
ORDER_WORD_RE = re.compile(
    r"\b(?:maal|stock|order|udhaar|udhar|aur|carton|cartons|bori|bag|bags|dibbe|dabbe|boxes|kg|goods|credit)\b"
    r"|माल|ऑर्डर|उधार|उधारी|डिब्बे|डब्बे|बोरी|गोणी|पोती|सामान|சரக்கு|பொருள்|பெட்டி|மூட்டை|கடன",
    re.I)
REQUEST_RE = re.compile(
    r"\b(?:bhej\s+(?:do|dena|dijiye|dijiyega)|bhijwa\s+(?:do|dena)|pahu(?:n)?cha\s+do|chahiye|chahie|chaiye|"
    r"send|dispatch|need|deliver)\b"
    r"|पाठवा|पाठवून\s+द्या|भेज\s+(?:दो|दीजिए|दीजिये)|भिजवा|चाहिए|चाहिये|हवी|हवे|पाहिजे|"
    r"அனுப்புங்கள்|அனுப்ப\s*முடியுமா|வேண்டும்",
    re.I)
NOT_AN_ORDER_RE = re.compile(
    r"\b(?:kam\s+aaya|nahi\s+aaya|nahin\s+aaya|kharab|galat|short|damage[d]?|toot|adhuri|wapas|return|credit\s+note|"
    r"wrong|only\s+received|bill|statement|challan|invoice|receipt|screenshot|hisaab\s+bhej)\b"
    r"|नहीं\s+आया|कम\s+आया|खराब|गलत|चुकीचे|आला\s+नाही|आले\s+नाही|बिल\s+भेज|बिल\s+पाठवा|குறைவ|தவறு|பில்",
    re.I)


# Asking for more TIME is not an order: "thoda aur time chahiye" has "aur" + "chahiye" but wants no goods.
TIME_ASK_RE = re.compile(
    r"\b(?:time|samay|waqt|mohlat|din|days?|hafta|week|period|muddat)\s+(?:aur\s+|more\s+)?"
    r"(?:chahiye|chahie|chaiye|do|de\s+do|dijiye|dena|need(?:ed)?|extend\w*)\b|\bextend\w*\b"
    r"|(?:समय|वक्त|मोहलत|मुदत|वेळ|दिवस|दिन)\s*(?:और\s+)?(?:चाहिए|चाहिये|दो|दीजिए|पाहिजे|द्या|हवा|हवे)"
    r"|அவகாசம்|நேரம்\s*வேண்டும்",
    re.I)


def is_order(text: str) -> bool:
    return bool(ORDER_WORD_RE.search(text) and REQUEST_RE.search(text)
                and not NOT_AN_ORDER_RE.search(text) and not TIME_ASK_RE.search(text))


# Gemma on SIE reads the reply first. Chosen on the tuned-on set (reranker 88% -> 100%), then run once on the
# held-out set (77% -> 100%, Marathi and Tamil 57% -> 100%, 7 replies each). See the README.
INTENT_SYSTEM = """You read one WhatsApp reply from an Indian shopkeeper who owes money to a distributor.
Replies may be in Hinglish, Hindi, Marathi, Tamil or English. Pick the ONE intent that says what the
shopkeeper mainly wants the distributor to do next:

promise_to_pay  - will pay the full amount later, often naming a day or date
partial_payment - is paying (or offers to pay) only part of the amount now, the rest later
paid_claim      - says the money has ALREADY been paid or sent (asks the distributor to check)
dispute         - disagrees with the bill or the goods: damaged, short, wrong rate, wrong bill, return
hardship        - a real crisis: death, illness, hospital, accident, flood, fire, family emergency
excuse          - vague delay with no date or amount: market is slow, give some time, will see
new_order       - wants more goods sent (even if it also promises to pay)

Answer with the intent name only."""

_intent_cache: dict[tuple[str, tuple[str, ...]], str] = {}


def _llm_intent(text: str, allowed: list[str]) -> str | None:
    """Gemma's pick among `allowed`, or None (off, offline, failed, or an answer that is not one of them)."""
    if not settings.llm_intent:
        return None
    key = (text, tuple(allowed))
    if key in _intent_cache:
        return _intent_cache[key]
    msg = sie.chat([{"role": "system", "content": INTENT_SYSTEM},
                    {"role": "user", "content": f"Allowed intents: {', '.join(allowed)}\n\nReply: {text}"}],
                   model=settings.intent_model, temperature=0.0, max_tokens=12, timeout=20)
    out = ((msg or {}).get("content") or "").strip().lower()
    pick = next((a for a in sorted(allowed, key=len, reverse=True) if a in out), None)
    if pick:
        if len(_intent_cache) > 2000:
            _intent_cache.clear()
        _intent_cache[key] = pick
    return pick


def read_reply(text: str) -> tuple[Intent, float, str]:
    """(intent, score, how). how: 'safety rule', 'order rule', 'gemma' or 'reranker'.
    The rules answer with score 1.0 and never ask a model; so does Gemma (it gives no score)."""
    if HARDSHIP_RE.search(text):
        return Intent.HARDSHIP, 1.0, "safety rule"
    if is_order(text):
        return Intent.NEW_ORDER, 1.0, "order rule"
    labels = dict(INTENT_LABELS)
    if FUTURE_RE.search(text) and not PAST_RE.search(text):
        labels.pop(Intent.PAID_CLAIM.value)          # "I will pay" is never "I have paid", for either model
    pick = _llm_intent(text, list(labels))
    if pick:
        return Intent(pick), 1.0, "gemma"
    label, score = sie.classify(text, labels)
    return Intent(label), score, "reranker"


def classify_scored(text: str) -> tuple[Intent, float]:
    """(intent, model score). The safety and order rules answer with score 1.0; they never ask the model."""
    intent, score, _ = read_reply(text)
    return intent, score


def classify_reply(text: str) -> Intent:
    return classify_scored(text)[0]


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
_DATE_MENTION = re.compile(r"\b(\d{1,2})\s*(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.I)
_RELATIVE_DAY = re.compile(
    r"\b(?:kal|parso|tomorrow|aaj\s+tak|today)\b|(?<![\u0900-\u097F])(?:कल|परसों|उद्या)(?![\u0900-\u097F])|நாளை", re.I)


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
    # The date must be the one the plan chose. Quoting the debtor's own last promise ("pichli baar kal bola tha")
    # is allowed, because that is a fact from the ledger.
    if ctx.get("ask_date"):
        want = ctx["ask_date"].split()
        for d, mon in _DATE_MENTION.findall(text):
            if len(want) == 2 and (int(d), mon[:3].lower()) != (int(want[0]), want[1][:3].lower()):
                return f"wrong date {d} {mon}"
        last = str(ctx.get("last_promise") or "")
        for rel in _RELATIVE_DAY.findall(text):
            if rel.lower() not in last.lower():
                return f"relative date '{rel}'"
    # Right customer: the first name must be there, and no other customer's name.
    first = (ctx.get("name") or "").strip()
    if first:
        if not re.search(re.escape(first), text, re.I):
            return "customer name missing"
        for other in ctx.get("others") or []:
            if other.lower() != first.lower() and re.search(rf"(?<!\w){re.escape(other)}(?!\w)", text, re.I):
                return f"mentions another customer ({other})"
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
        f"Address the customer by the name \"{ctx.get('name') or debtor.name.split()[0]}\" exactly as spelled, "
        "in Roman letters, even when you write in another script. Do not name anyone else. "
        f"If you ask for a date, use {ctx['ask_date']} and no other date; do not say kal, parso or tomorrow. "
        "Never threaten. Never mention police, court, "
        "family members, neighbours or public shaming. Use the relationship notes only to be kinder. "
        "Reply with the message text only."
    )
    facts = {k: v for k, v in ctx.items() if k != "others"}       # other customers' names stay out of the prompt
    user = (f"Tone: {decision.tone.value}\nWhy: {decision.reason}\nNotes: {decision.evidence}\n"
            f"Facts: {facts}")
    return llm.chat(system, user)


# Drafts an LLM wrote (and the checks passed), by text -> "sie" or "external". Anything else is a template.
# Keyed by the text, not the customer, so one visitor's re-draft never relabels another visitor's card.
LLM_WRITTEN: dict[str, str] = {}


def written_by(text: str) -> str:
    return LLM_WRITTEN.get(text, "template")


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
                if len(LLM_WRITTEN) > 2000:
                    LLM_WRITTEN.clear()
                LLM_WRITTEN[out] = llm.backend()
                events.emit("draft", source="llm", debtor=debtor.id, via=LLM_WRITTEN[out])
                return out
            log.warning("LLM draft for %s rejected (%s); using template", debtor.id, why)
            events.emit("draft", source="template", debtor=debtor.id, reason=why)
        else:
            events.emit("draft", source="template", debtor=debtor.id, reason="llm unavailable")
    return _template(decision, debtor, ctx)
