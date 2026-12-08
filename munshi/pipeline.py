"""Pipeline: wires Reconciler, Strategist, Negotiator, Guardian, Credit Gate and the brief.

Morning run:  reconcile SMS -> decide per debtor -> draft -> Guardian -> brief.
Reply run:    classify reply -> update ledger / memory -> next move (or Credit Gate).
Nothing is ever sent from here; the owner approves drafts from the brief.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from . import brief as brief_mod
from . import facts as facts_mod
from .agents import credit_gate, guardian, negotiator, reconciler, strategist
from .config import settings
from .memory import RelationshipMemory
from .schemas import Debtor, Decision, Intent, Invoice, Payment, Promise, Tone

MIN_MATCH_CONFIDENCE = 0.5
PROMISE_GRACE_DAYS = 1        # a promise is broken the day after its date passes unpaid


@dataclass
class ReplyOutcome:
    intent: Intent
    action: str
    promise: Promise | None = None
    gate: credit_gate.GateResult | None = None
    facts: facts_mod.Facts | None = None       # what the reply names: invoice, money, people (SIE extract)
    invoice: Invoice | None = None             # the invoice a dispute or claim is about
    requested: float = 0.0                     # money asked for in a new order (0 = not said)


class Pipeline:
    def __init__(self, debtors: list[Debtor], invoices: list[Invoice],
                 promises: list[Promise], business: str = "Aapki dukaan",
                 memory: RelationshipMemory | None = None,
                 msmed_eligible: bool | None = None) -> None:
        self.debtors = debtors
        # MSMED Act notices only for Udyam-registered micro / small suppliers (MUNSHI_UDYAM_MSE)
        self.msmed_eligible = settings.udyam_registered_mse if msmed_eligible is None else msmed_eligible
        self.invoices = invoices
        self.promises = promises
        self.business = business
        self.memory = memory
        self.payments: list[Payment] = []
        self.unmatched: list[Payment] = []
        self.last_sent: dict[str, date] = {}       # debtor -> day we last messaged them
        self.last_reply: dict[str, date] = {}      # debtor -> day they last wrote to us
        self.formal_sent: dict[str, date] = {}     # debtor -> day the MSMED notice went (once only)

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

    def close_promises(self, day: date) -> list[Promise]:
        """Close open promises: kept once the money arrives, broken once the date passes unpaid.

        Kept means paid since the promise was made: the promised amount (90% is enough),
        or the whole balance. Returns the promises closed by this call.
        """
        closed: list[Promise] = []
        for p in self.promises:
            if p.kept is not None:
                continue
            paid = sum(x.amount for x in self.payments
                       if x.matched_debtor == p.debtor_id and x.received_on >= p.made_on)
            owed = sum(i.outstanding for i in self.invoices if i.debtor_id == p.debtor_id)
            if paid and (owed <= 0 or (p.amount and paid >= 0.9 * p.amount)):
                p.kept = True
            elif (day - p.due_on).days > PROMISE_GRACE_DAYS:
                p.kept = False
            else:
                continue
            closed.append(p)
        return closed

    def record_sent(self, debtor_id: str, day: date, tone: Tone | None = None) -> None:
        self.last_sent[debtor_id] = day
        if tone == Tone.FORMAL:
            self.formal_sent.setdefault(debtor_id, day)

    def silent_days(self, debtor_id: str, day: date) -> int | None:
        """Days since our last message, if they have not replied since. None if not waiting on them."""
        sent = self.last_sent.get(debtor_id)
        if sent is None or self.last_reply.get(debtor_id, date.min) >= sent:
            return None
        return (day - sent).days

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
            # lets the Negotiator check an LLM draft names the right customer and nobody else
            "name": debtor.name.split()[0],
            "others": [d.name.split()[0] for d in self.debtors if d.id != debtor.id],
        }

    def decide_one(self, debtor_id: str, day: date) -> Decision | None:
        """Today's plan for one customer (None when nothing is owed). Also used when the owner teaches Munshi
        something new about a customer, so the plan changes at once, not tomorrow."""
        d = next(x for x in self.debtors if x.id == debtor_id)
        dec = strategist.decide(d, self.invoices, self.promises, day, self.memory,
                                msmed_eligible=self.msmed_eligible,
                                silent_days=self.silent_days(d.id, day),
                                formal_sent_on=self.formal_sent.get(d.id))
        if not dec.needs_owner_approval:           # nothing owed: say nothing
            return None
        dec.draft = negotiator.draft(dec, d, self._context(d, day))
        return guardian.apply(dec)

    def decisions(self, day: date) -> list[Decision]:
        return [dec for d in self.debtors if (dec := self.decide_one(d.id, day))]

    def morning(self, day: date) -> tuple[brief_mod.Brief, str, list[Decision]]:
        closed = self.close_promises(day)
        decs = self.decisions(day)
        b = brief_mod.build(day, self.debtors, self.invoices, self.promises,
                            self.payments, decs, closed)
        return b, brief_mod.render(b, self.debtors), decs

    # 3. money out / words in
    def handle_reply(self, debtor_id: str, text: str, day: date) -> ReplyOutcome:
        debtor = self._debtor(debtor_id)
        self.last_reply[debtor_id] = day
        intent = negotiator.classify_reply(text)

        if intent in (Intent.PROMISE_TO_PAY, Intent.PARTIAL_PAYMENT):
            p = negotiator.capture_promise(debtor, text, day)
            if p:
                self.promises.append(p)
                return ReplyOutcome(intent, f"Promise saved for {p.due_on:%d %b}", p)
            return ReplyOutcome(intent, "No date given. Ask for a specific date.")

        if intent == Intent.DISPUTE:
            f = facts_mod.read(text)
            open_inv = sorted((i for i in self.invoices if i.debtor_id == debtor_id
                               and i.outstanding > 0 and not i.disputed), key=lambda i: i.due_on)
            mine = [i for i in self.invoices if i.debtor_id == debtor_id and i.outstanding > 0]
            inv, why = facts_mod.which_invoice(f, mine)
            if inv is None and open_inv:
                inv, why = open_inv[0], "none named: the oldest open invoice"
            elif inv is None and mine:
                inv, why = next((i for i in mine if i.disputed), mine[0]), "none named: already under dispute"
            if inv:
                inv.disputed = True              # pause that amount only
            if self.memory:
                self.memory.add(debtor_id, f"Dispute on {day}: {text}", "message")
            where = f"{inv.id} ({why})" if inv else "no open invoice"
            return ReplyOutcome(intent, f"Dispute logged on {where}. Chasing paused on that invoice.",
                                facts=f, invoice=inv)

        if intent == Intent.HARDSHIP:
            if self.memory:
                self.memory.add(debtor_id, f"Hardship on {day}: {text}", "message")
            debtor.notes.append(f"Hardship reported {day}: {text}")
            return ReplyOutcome(intent, "Hardship noted. Paused. Owner to call personally.")

        if intent == Intent.PAID_CLAIM:
            f = facts_mod.read(text)
            mine = [i for i in self.invoices if i.debtor_id == debtor_id and i.outstanding > 0]
            inv, _ = facts_mod.which_invoice(f, mine)
            claim = (f" ₹{f.amounts[0]:,.0f}" if f.amounts else "") + (f" on {inv.id}" if inv else "")
            return ReplyOutcome(intent, f"Claimed paid{claim}. Hold chasing until the bank SMS is checked.",
                                facts=f, invoice=inv)

        if intent == Intent.NEW_ORDER:
            f = facts_mod.read(text)
            requested = f.amounts[0] if f.amounts else 0.0       # "30 bag" is a quantity, not ₹30
            gate = credit_gate.evaluate(debtor, self.invoices, self.promises, requested, day)
            return ReplyOutcome(intent, f"Credit Gate: {gate.verdict.value}", gate=gate,
                                facts=f, requested=requested)

        return ReplyOutcome(intent, "Stalling. Keep the current plan and follow up.")
