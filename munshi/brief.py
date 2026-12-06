"""Aaj ka Hisaab: the owner's morning brief, sent on WhatsApp.

Takes already-reconciled payments and the Strategist's decisions. Numbered
chase items let the owner approve a draft by replying 1 / 2 / 3.
"""
from __future__ import annotations

from .fmt import inr

from dataclasses import dataclass, field
from datetime import date, timedelta

from .promises import reliability_score
from .schemas import Debtor, Decision, Invoice, Payment, Promise, Tone


@dataclass
class Brief:
    day: date
    paid: list[tuple[str, float]] = field(default_factory=list)
    promised_today: list[tuple[str, float | None]] = field(default_factory=list)
    kept: list[tuple[str, float | None]] = field(default_factory=list)      # closed since last brief
    broken: list[tuple[str, float | None]] = field(default_factory=list)
    chase: list[Decision] = field(default_factory=list)       # numbered 1..n
    owner_only: list[Decision] = field(default_factory=list)  # pause / escalate / formal
    total_outstanding: float = 0.0
    expected_week: float = 0.0                                # reliability-weighted


def build(day: date, debtors: list[Debtor], invoices: list[Invoice], promises: list[Promise],
          payments: list[Payment], decisions: list[Decision],
          closed: list[Promise] | None = None) -> Brief:
    names = {d.id: d.name for d in debtors}
    b = Brief(day)
    for p in closed or []:
        (b.kept if p.kept else b.broken).append((names.get(p.debtor_id, p.debtor_id), p.amount))
    b.paid = [(names.get(p.matched_debtor, p.payer_text), p.amount)
              for p in payments if p.received_on == day]
    b.total_outstanding = sum(i.outstanding for i in invoices if i.outstanding > 0)

    for p in promises:
        if p.kept is not None:
            continue
        prs = reliability_score([q for q in promises if q.debtor_id == p.debtor_id])
        if p.due_on == day:
            b.promised_today.append((names.get(p.debtor_id, p.debtor_id), p.amount))
        if day <= p.due_on <= day + timedelta(days=7) and p.amount:
            b.expected_week += p.amount * prs

    for d in decisions:
        if d.blocked_by_guardian:
            b.owner_only.append(d)
        elif d.tone in (Tone.WARM, Tone.FIRM, Tone.PLAN):
            b.chase.append(d)
        elif d.tone in (Tone.PAUSE, Tone.ESCALATE, Tone.FORMAL):
            b.owner_only.append(d)
    return b


def render(b: Brief, debtors: list[Debtor]) -> str:
    names = {d.id: d.name for d in debtors}
    L = [f"*Aaj ka Hisaab* - {b.day:%d %b %Y}", ""]
    L.append("*Aaj paisa aaya:*")
    L += [f"  {n}: Rs {inr(a)}" for n, a in b.paid] or ["  Kuch nahi"]
    if b.kept:
        L += ["", "*Vaada nibhaya:*"]
        L += [f"  {n}" + (f": Rs {inr(a)}" if a else "") for n, a in b.kept]
    if b.broken:
        L += ["", "*Vaada toota:*"]
        L += [f"  {n}" + (f": Rs {inr(a)}" if a else "") for n, a in b.broken]
    if b.promised_today:
        L += ["", "*Aaj ka vaada:*"]
        L += [f"  {n}" + (f": Rs {inr(a)}" if a else "") for n, a in b.promised_today]
    L += ["", f"*Baaki udhaar:* Rs {inr(b.total_outstanding)}",
          f"*Is hafte ayega (andaaza):* Rs {inr(b.expected_week)}", ""]
    if b.chase:
        L.append("*Reply 1, 2, 3 to send:*")
        for n, d in enumerate(b.chase, 1):
            L.append(f"  {n}. {names.get(d.debtor_id, d.debtor_id)} [{d.tone.value}] - {d.reason}")
    if b.owner_only:
        L += ["", "*Aapko dekhna hai (no message sent):*"]
        for d in b.owner_only:
            L.append(f"  - {names.get(d.debtor_id, d.debtor_id)} [{d.tone.value}] - {d.reason}")
    return "\n".join(L)
