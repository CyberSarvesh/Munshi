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

SMS_RE = re.compile(
    r"(?:rs\.?|inr|₹)\s?(?P<amt>[\d,]+(?:\.\d+)?).*?credited.*?(?:by|from)\s*(?:upi/cr/(?:\d+/)?)?(?P<payer>[A-Za-z .]+)",
    re.I | re.S,
)


def parse_sms(raw: str, received_on: date) -> Payment | None:
    m = SMS_RE.search(raw)
    if not m:
        return None
    return Payment(raw=raw, amount=float(m.group("amt").replace(",", "")),
                   received_on=received_on, payer_text=m.group("payer").strip())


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
        s = score + (0.25 if exact else 0.0)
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
