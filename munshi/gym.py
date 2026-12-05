"""Debtor Gym: scripted debtor personas with hidden ground truth, run against the Pipeline.

Each persona knows when it would really pay and how it reacts to pressure.
The owner is simulated: every non-blocked chase draft is approved and sent.
Deterministic and offline. Swap `Persona.react` for an LLM to get richer replies.

Metrics: recovery rate, days-to-cash, relationship score, intent accuracy,
reconciliation accuracy, Guardian violations (target 0).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import timedelta

from . import mock_data as m
from .agents import guardian, reconciler
from .pipeline import Pipeline
from .schemas import Intent, Tone

PRESSURE = {Tone.WARM: 0.0, Tone.PLAN: 0.0, Tone.FIRM: 0.05, Tone.FORMAL: 0.15}
RESEND_AFTER_DAYS = 3


@dataclass
class Reaction:
    reply: str | None = None
    intent: Intent | None = None          # ground truth for the reply
    pays: float = 0.0
    fraction_of_total: bool = False


@dataclass
class Persona:
    debtor_id: str
    kind: str
    nudges: int = 0
    paid_out: float = 0.0
    sentiment: float = 1.0
    first_cash_day: int | None = None

    def react(self, tone: Tone, day: int, outstanding: float) -> Reaction:
        self.nudges += 1
        k = self.kind
        if k == "honest_late":
            if self.nudges >= 2:
                return Reaction("Bhai 10 tareekh ko pakka bhej dunga", Intent.PROMISE_TO_PAY, outstanding)
            return Reaction("Bhej dunga jaldi", Intent.PROMISE_TO_PAY)
        if k == "excuser":
            if self.nudges >= 3 and tone in (Tone.FIRM, Tone.FORMAL):
                return Reaction("Theek hai kal pakka bhej dunga", Intent.PROMISE_TO_PAY, outstanding)
            return Reaction("Market bahut slow hai, thoda wait karo", Intent.EXCUSE)
        if k == "disputer":
            return Reaction("Maal kam aaya tha, bill galat hai", Intent.DISPUTE)
        if k == "partial":
            if self.nudges == 1:
                return Reaction("Abhi 10 hazaar bhej rahi hoon, baaki baad mein",
                                Intent.PARTIAL_PAYMENT, 10000)
            return Reaction("Baaki friday tak bhej dungi", Intent.PROMISE_TO_PAY, outstanding)
        if k == "hardship":
            return Reaction("Ghar mein tabiyat theek nahi, hospital mein hai", Intent.HARDSHIP)
        return Reaction()                 # ghost: never replies, never pays


PERSONA_KINDS = {"d1": "honest_late", "d2": "excuser", "d3": "disputer",
                 "d4": "ghost", "d5": "partial", "d6": "hardship"}

# (sms, expected debtor id): messy payer names, as banks send them
RECON_CASES = [
    ("Rs 42000.00 credited by UPI/CR/412345/RAMESH K", "d1"),
    ("Rs 15000 credited from SHARMA TRADERS", "d2"),
    ("Rs 10000.00 credited by UPI/CR/998877/K IYER", "d5"),
    ("Rs 60000 credited by ANIL PATIL", "d3"),
]


@dataclass
class GymReport:
    recovery_rate: float
    days_to_cash: float | None
    relationship_score: float
    intent_accuracy: float
    reconciliation_accuracy: float
    guardian_violations: int
    per_persona: dict = field(default_factory=dict)

    def summary(self) -> str:
        d = "n/a" if self.days_to_cash is None else f"{self.days_to_cash:.1f}"
        return (f"Recovery {self.recovery_rate:.0%} | days-to-cash {d} | "
                f"relationship {self.relationship_score:.2f} | intent acc {self.intent_accuracy:.0%} | "
                f"recon acc {self.reconciliation_accuracy:.0%} | guardian violations {self.guardian_violations}")


def reconciliation_accuracy() -> float:
    hits = 0
    for sms, want in RECON_CASES:
        p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), [])
        pay = p.ingest_sms(sms, m.TODAY)
        hits += bool(pay and pay.matched_debtor == want)
    return hits / len(RECON_CASES)


def run(days: int = 30) -> GymReport:
    pipe = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES),
                    copy.deepcopy(m.PROMISES), "Gym Traders")
    personas = {d: Persona(d, k) for d, k in PERSONA_KINDS.items()}
    owed0 = sum(i.outstanding for i in pipe.invoices)
    last_sent: dict[str, int] = {}
    intent_hits = intent_total = violations = 0

    for day in range(days):
        today = m.TODAY + timedelta(days=day)
        for dec in pipe.decisions(today):
            per = personas[dec.debtor_id]
            # The simulated owner approves formal notices; Guardian still checks the text.
            formal_ok = dec.tone == Tone.FORMAL and dec.blocked_by_guardian == "formal_needs_owner"
            if dec.tone in (Tone.PAUSE, Tone.ESCALATE) or (dec.blocked_by_guardian and not formal_ok):
                continue                              # owner-only: no auto-send
            if not dec.draft or day - last_sent.get(dec.debtor_id, -99) < RESEND_AFTER_DAYS:
                continue
            if not guardian.check(dec.draft, dec.tone, owner_approved=True).ok:
                violations += 1                       # a sendable draft broke a rule
                continue
            last_sent[dec.debtor_id] = day
            per.sentiment = max(0.0, per.sentiment - PRESSURE.get(dec.tone, 0.0))
            outstanding = sum(i.outstanding for i in pipe.invoices
                              if i.debtor_id == dec.debtor_id and not i.disputed)
            r = per.react(dec.tone, day, outstanding)
            if r.reply:
                out = pipe.handle_reply(dec.debtor_id, r.reply, today)
                intent_total += 1
                intent_hits += out.intent == r.intent
            if r.pays > 0:
                _pay(pipe, per, r.pays, day)

    owed1 = sum(i.outstanding for i in pipe.invoices)
    firsts = [p.first_cash_day for p in personas.values() if p.first_cash_day is not None]
    return GymReport(
        recovery_rate=round((owed0 - owed1) / owed0, 3),
        days_to_cash=(sum(firsts) / len(firsts)) if firsts else None,
        relationship_score=round(sum(p.sentiment for p in personas.values()) / len(personas), 3),
        intent_accuracy=(intent_hits / intent_total) if intent_total else 0.0,
        reconciliation_accuracy=reconciliation_accuracy(),
        guardian_violations=violations,
        per_persona={p.debtor_id: {"kind": p.kind, "paid": p.paid_out, "nudges": p.nudges,
                                   "sentiment": round(p.sentiment, 2)} for p in personas.values()},
    )


def _pay(pipe: Pipeline, per: Persona, amount: float, day: int) -> None:
    left = amount
    for inv in sorted((i for i in pipe.invoices if i.debtor_id == per.debtor_id
                       and i.outstanding > 0 and not i.disputed), key=lambda i: i.due_on):
        take = min(left, inv.outstanding)
        inv.paid += take
        per.paid_out += take
        left -= take
        if left <= 0:
            break
    if per.paid_out > 0 and per.first_cash_day is None:
        per.first_cash_day = day


if __name__ == "__main__":
    rep = run()
    print(rep.summary())
    for k, v in rep.per_persona.items():
        print(k, v)
