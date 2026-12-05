"""Pipeline: wires Reconciler, Strategist, Negotiator, Guardian, Credit Gate and the brief.

Morning run:  reconcile SMS -> decide per debtor -> draft -> Guardian -> brief.
Reply run:    classify reply -> update ledger / memory -> next move (or Credit Gate).
Nothing is ever sent from here; the owner approves drafts from the brief.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from . import brief as brief_mod
from .agents import credit_gate, guardian, negotiator, reconciler, strategist
from .memory import RelationshipMemory
from .promises import parse_amount
from .schemas import Debtor, Decision, Intent, Invoice, Payment, Promise, Tone

MIN_MATCH_CONFIDENCE = 0.5


@dataclass
class ReplyOutcome:
    intent: Intent
    action: str
    promise: Promise | None = None
    gate: credit_gate.GateResult | None = None


class Pipeline:
    def __init__(self, debtors: list[Debtor], invoices: list[Invoice],
                 promises: list[Promise], business: str = "Aapki dukaan",
                 memory: RelationshipMemory | None = None) -> None:
        self.debtors = debtors
        self.invoices = invoices
        self.promises = promises
        self.business = business
        self.memory = memory
        self.payments: list[Payment] = []
        self.unmatched: list[Payment] = []

    def _debtor(self, debtor_id: str) -> Debtor:
        return next(d for d in self.debtors if d.id == debtor_id)

    # 1. money in
    def ingest_sms(self, raw: str, day: date) -> Payment | None:
        pay = reconciler.parse_sms(raw, day)
        if not pay:
            return None
        reconciler.match(pay, self.debtors, self.invoices)
        if pay.matched_debtor and pay.match_confidence >= MIN_MATCH_CONFIDENCE:
            reconciler.apply(pay, self.invoices)
            self.payments.append(pay)
        else:
            pay.matched_debtor = None       # owner must confirm; never guess
            self.unmatched.append(pay)
        return pay

    # 2. decide + draft + check
    def _context(self, debtor: Debtor, day: date) -> dict:
        open_inv = [i for i in self.invoices if i.debtor_id == debtor.id and i.outstanding > 0]
        mine = sorted((p for p in self.promises if p.debtor_id == debtor.id),
                      key=lambda p: p.made_on, reverse=True)
        return {
            "biz": self.business,
            "amount": sum(i.outstanding for i in open_inv),
            "invoices": ", ".join(i.id for i in open_inv),
            "days_overdue": max([(day - i.due_on).days for i in open_inv], default=0),
            "last_promise": mine[0].source_text if mine else None,
            "ask_date": (day + timedelta(days=7)).strftime("%d %b"),
        }

    def decisions(self, day: date) -> list[Decision]:
        out: list[Decision] = []
        for d in self.debtors:
            dec = strategist.decide(d, self.invoices, self.promises, day, self.memory)
            if not dec.needs_owner_approval:       # nothing owed: say nothing
                continue
            dec.draft = negotiator.draft(dec, d, self._context(d, day))
            out.append(guardian.apply(dec))
        return out

    def morning(self, day: date) -> tuple[brief_mod.Brief, str, list[Decision]]:
        decs = self.decisions(day)
        b = brief_mod.build(day, self.debtors, self.invoices, self.promises,
                            self.payments, decs)
        return b, brief_mod.render(b, self.debtors), decs

    # 3. money out / words in
    def handle_reply(self, debtor_id: str, text: str, day: date) -> ReplyOutcome:
        debtor = self._debtor(debtor_id)
        intent = negotiator.classify_reply(text)

        if intent in (Intent.PROMISE_TO_PAY, Intent.PARTIAL_PAYMENT):
            p = negotiator.capture_promise(debtor, text, day)
            if p:
                self.promises.append(p)
                return ReplyOutcome(intent, f"Promise saved for {p.due_on:%d %b}", p)
            return ReplyOutcome(intent, "No date given. Ask for a specific date.")

        if intent == Intent.DISPUTE:
            open_inv = sorted((i for i in self.invoices if i.debtor_id == debtor_id
                               and i.outstanding > 0 and not i.disputed), key=lambda i: i.due_on)
            if open_inv:
                open_inv[0].disputed = True      # pause that amount only
            if self.memory:
                self.memory.add(debtor_id, f"Dispute on {day}: {text}", "message")
            return ReplyOutcome(intent, "Dispute logged. Chasing paused on that invoice.")

        if intent == Intent.HARDSHIP:
            if self.memory:
                self.memory.add(debtor_id, f"Hardship on {day}: {text}", "message")
            debtor.notes.append(f"Hardship reported {day}: {text}")
            return ReplyOutcome(intent, "Hardship noted. Paused. Owner to call personally.")

        if intent == Intent.PAID_CLAIM:
            return ReplyOutcome(intent, "Claimed paid. Hold chasing until the bank SMS is checked.")

        if intent == Intent.NEW_ORDER:
            gate = credit_gate.evaluate(debtor, self.invoices, self.promises,
                                        parse_amount(text) or 0.0, day)
            return ReplyOutcome(intent, f"Credit Gate: {gate.verdict.value}", gate=gate)

        return ReplyOutcome(intent, "Stalling. Keep the current plan and follow up.")
