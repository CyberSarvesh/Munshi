"""Reconciler: matches incoming UPI / bank SMS credits to debtors and open invoices.

The #1 way collection bots embarrass a business is chasing someone who already
paid. Bank SMS payer names are messy ("UPI/CR/RAMESH K/okaxis"), so we:
  1. parse amount + payer text from the SMS,
  2. encode payer text vs every debtor's name/shop/UPI aliases (SIE encode),
  3. rerank the top candidates (SIE score),
  4. boost candidates with an open invoice of exactly that amount.
"""
from __future__ import annotations

import re
from datetime import date
from difflib import SequenceMatcher

from .. import sie
from ..schemas import Debtor, Invoice, Payment

AMT_RE = re.compile(r"(?:rs\.?|inr|₹)\s?(?P<amt>[\d,]+(?:\.\d+)?)", re.I)
CREDIT_RE = re.compile(r"\b(credited|credit|cr|received)\b", re.I)
PAYER_PATTERNS = [
    # UPI/CR/412345/RAMESH K/HDFC ...
    re.compile(r"UPI/CR/\d+/(?P<p>[A-Za-z][A-Za-z .]*?)\s*/", re.I),
    # NEFT CR SHARMA TRADERS Rs 15000
    re.compile(r"(?:NEFT|IMPS|RTGS)[\s-]*CR[\s-]*(?P<p>[A-Za-z][A-Za-z .]*?)\s+(?:rs|inr|₹)", re.I),
    # ... credited by / from RAMESH K · by NEFT-IYER STORES-CHN · by UPI/LAKSHMI IYER · by IMPS from X
    re.compile(r"(?:by|from)\s+(?:(?:UPI|NEFT|IMPS|RTGS|VPA)\b[\s/-]*(?:CR[\s/-]*)?(?:\d+/)?(?:from\s+)?)?"
               r"(?P<p>[A-Za-z][A-Za-z .]*)", re.I),
]
DATE_IN_SMS = re.compile(r"\b(\d{1,2})[-/](\d{1,2}|[A-Za-z]{3})[-/](\d{2,4})\b")
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _sms_date(raw: str) -> date | None:
    m = DATE_IN_SMS.search(raw)
    if not m:
        return None
    try:
        mo = int(m.group(2)) if m.group(2).isdigit() else _MONTHS.index(m.group(2).lower()) + 1
        y = int(m.group(3))
        return date(y + 2000 if y < 100 else y, mo, int(m.group(1)))
    except (ValueError, IndexError):
        return None


def parse_sms(raw: str, received_on: date) -> Payment | None:
    """Handles the common bank / UPI credit formats. Debits and OTPs return None."""
    amt = AMT_RE.search(raw)
    if not amt or not CREDIT_RE.search(raw):
        return None
    payer = None
    for pat in PAYER_PATTERNS:
        m = pat.search(raw)
        if m:
            payer = re.split(r"\s+(?:on|via|ref|rs|inr)\b", m.group("p"), flags=re.I)[0].strip()
            break
    if not payer:
        return None
    return Payment(raw=raw, amount=float(amt.group("amt").replace(",", "")),
                   received_on=_sms_date(raw) or received_on, payer_text=payer)


def normalise_payer(text: str) -> str:
    """Make a bank's payer text look like a name: 'laxmi.iyer@okaxis' -> 'laxmi iyer'."""
    t = text.strip().split("@")[0]                 # drop the @bank part of a UPI handle
    t = re.sub(r"[._\-\d]+", " ", t)               # handle separators and digits are not part of a name
    return re.sub(r"\s+", " ", t).strip()


def _tokens(s: str) -> list[str]:
    # 'x' -> 'ksh' so that Laxmi and Lakshmi read the same
    return [t.replace("x", "ksh") for t in re.findall(r"[a-z]+", s.lower())]


def name_similarity(a: str, b: str) -> float:
    """Lexical match between two names, 0..1.

    Words may differ by a letter (Laxmi / Lakshmi), but Ramesh is not Rajesh. And sharing one word
    (just the surname Kumar) is not a match: most of the words must agree, or the score is 0.
    """
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    sims = [s for s in (max(SequenceMatcher(None, x, y).ratio() for y in tb) for x in ta) if s >= 0.88]
    inter = sum(sims)
    soft = inter / (len(ta) + len(tb) - inter) if inter else 0.0
    if soft < 0.6:
        return 0.0
    return round(0.7 * soft + 0.3 * SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio(), 4)


MODEL_CAP = 0.45     # below the 0.5 cut-off: a model score alone cannot confirm a surname-only match


def _shares_a_word(a: str, b: str) -> bool:
    """True if some word of `a` is (nearly) a word of `b`. Used to spot surname-only look-alikes."""
    tb = _tokens(b)
    return any(SequenceMatcher(None, x, y).ratio() >= 0.88 for x in _tokens(a) for y in tb)


def _names(d: Debtor) -> list[str]:
    """Everything a bank might call this debtor. Each one is scored on its own, so a long
    profile string cannot dilute a good match on the shop name or a UPI alias."""
    return list(dict.fromkeys(n for n in [d.name, d.shop, *d.upi_aliases] if n))


def match(payment: Payment, debtors: list[Debtor], invoices: list[Invoice]) -> Payment:
    q = normalise_payer(payment.payer_text) or payment.payer_text
    cands = [(i, n) for i, d in enumerate(debtors) for n in _names(d)]

    # SIE: embed every name, shortlist the debtors whose best name is closest, then rerank those names.
    # Offline there is no model: the local stand-in is cruder than the lexical check below, and it would
    # score "RAJESH KUMAR" close to "Ramesh Kumar", so it is not used.
    model: dict[int, float] = {}
    if sie.is_live():
        qv = sie.embed([q])[0]
        vecs = sie.embed([n for _, n in cands])
        near: dict[int, float] = {}
        for (i, _), v in zip(cands, vecs):
            near[i] = max(near.get(i, -1.0), sie.cosine(qv, v))
        short = set(sorted(near, key=lambda i: -near[i])[:5])
        pool = [(i, n) for i, n in cands if i in short]
        for idx, score in sie.rerank(q, [n for _, n in pool], top_k=len(pool)):
            model[pool[idx][0]] = max(model.get(pool[idx][0], 0.0), score)

    # Name similarity runs over every debtor (cheap, no network), so a good lexical match is never
    # lost to the shortlist. The model can only raise the score, never lower it.
    lexical: dict[int, float] = {}
    for i, n in cands:
        lexical[i] = max(lexical.get(i, 0.0), name_similarity(q, n))

    # A name with a word in common but no real name match (Rajesh Kumar / Ramesh Kumar share "kumar") is the
    # classic wrong match. The model may like it; the owner is asked instead (see MODEL_CAP).
    sharing = {i for i, n in cands if _shares_a_word(q, n)}

    best, best_score = None, 0.0
    raw = payment.payer_text.strip().upper()
    for i, d in enumerate(debtors):
        exact = any(abs(inv.outstanding - payment.amount) < 1
                    for inv in invoices if inv.debtor_id == d.id)
        # the bank's payer name is one we have seen from this debtor before: strong evidence
        known = raw in (a.upper() for a in d.upi_aliases)
        m = model.get(i, 0.0)
        if i in sharing and lexical.get(i, 0.0) == 0.0 and not (known or exact):
            m = min(m, MODEL_CAP)
        score = max(m, lexical.get(i, 0.0))
        s = score + (0.25 if exact else 0.0) + (0.4 if known else 0.0)
        if s > best_score:
            best, best_score = d, s
    if best:
        payment.matched_debtor, payment.match_confidence = best.id, round(min(best_score, 1.0), 2)
    return payment


def apply(payment: Payment, invoices: list[Invoice]) -> list[str]:
    """Allocate a matched payment to the debtor's oldest undisputed invoices first."""
    log, left = [], payment.amount
    for inv in sorted((i for i in invoices if i.debtor_id == payment.matched_debtor
                       and i.outstanding > 0 and not i.disputed), key=lambda i: i.due_on):
        take = min(left, inv.outstanding)
        inv.paid += take
        left -= take
        log.append(f"₹{take:,.0f} → {inv.id}")
        if left <= 0:
            break
    return log
