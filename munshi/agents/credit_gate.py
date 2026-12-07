"""Credit Gate: when a debtor asks for more goods on credit, say allow / limit / hold."""
from __future__ import annotations

from ..fmt import inr

from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from ..promises import reliability_score
from ..schemas import Debtor, Invoice, Promise

BASE_LIMIT = 100_000.0       # owner-set base exposure per debtor
HOLD_DAYS = 45               # oldest overdue invoice beyond this -> hold
HOLD_SCORE = 0.3
HARDSHIP_WORDS = ("lost", "husband", "father", "illness", "hospital", "struggling", "tabiyat")


class Verdict(str, Enum):
    ALLOW = "allow"
    LIMIT = "allow_up_to"
    HOLD = "hold"


@dataclass
class GateResult:
    verdict: Verdict
    limit: float
    reason: str
    evidence: list[str] = field(default_factory=list)


def evaluate(debtor: Debtor, invoices: list[Invoice], promises: list[Promise],
             requested: float, today: date, base_limit: float = BASE_LIMIT) -> GateResult:
    open_inv = [i for i in invoices if i.debtor_id == debtor.id and i.outstanding > 0]
    outstanding = sum(i.outstanding for i in open_inv)
    days_over = max([(today - i.due_on).days for i in open_inv], default=0)
    prs = reliability_score([p for p in promises if p.debtor_id == debtor.id])
    ev = [f"Outstanding Rs {inr(outstanding)}", f"Oldest overdue {max(days_over, 0)} days",
          f"Promise reliability {prs:.2f}"]
    text = " ".join(debtor.notes).lower()

    if any(i.disputed for i in open_inv):
        return GateResult(Verdict.HOLD, 0, "Open dispute. Settle it before new credit.", ev)
    if days_over > HOLD_DAYS:
        return GateResult(Verdict.HOLD, 0, f"Invoice is {days_over} days overdue.", ev)
    if prs < HOLD_SCORE:
        return GateResult(Verdict.HOLD, 0, f"Reliability {prs:.2f} is too low.", ev)
    if any(w in text for w in HARDSHIP_WORDS):
        return GateResult(Verdict.HOLD, 0, "Debtor under hardship. Owner should decide.", ev)

    cap = base_limit * (0.5 + prs)
    headroom = round(cap - outstanding, 2)
    ev.append(f"Credit cap Rs {inr(cap)}")
    if headroom <= 0:
        return GateResult(Verdict.HOLD, 0, "Already at the credit cap.", ev)
    if requested <= 0:                       # they did not say how much: give the owner the ceiling, not "₹0"
        return GateResult(Verdict.LIMIT, headroom,
                          f"Amount not given. Up to Rs {inr(headroom)} fits under the cap.", ev)
    if headroom >= requested:
        return GateResult(Verdict.ALLOW, requested, "Within the credit cap.", ev)
    return GateResult(Verdict.LIMIT, headroom,
                      f"Only Rs {inr(headroom)} fits under the cap.", ev)
