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


def match(payment: Payment, debtors: list[Debtor], invoices: list[Invoice]) -> Payment:
    profiles = [f"{d.name} {d.shop} {' '.join(d.upi_aliases)}" for d in debtors]
    qv = sie.embed([payment.payer_text])[0]
    vecs = sie.embed(profiles)
    shortlist = sorted(range(len(debtors)), key=lambda i: -sie.cosine(qv, vecs[i]))[:5]
    ranked = sie.rerank(payment.payer_text, [profiles[i] for i in shortlist], top_k=5)

    best, best_score = None, 0.0
    for idx, score in ranked:
        d = debtors[shortlist[idx]]
        exact = any(abs(inv.outstanding - payment.amount) < 1
                    for inv in invoices if inv.debtor_id == d.id)
        # the bank's payer name is one we have seen from this debtor before: strong evidence
        known = payment.payer_text.strip().upper() in (a.upper() for a in d.upi_aliases)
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
