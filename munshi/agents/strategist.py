"""Strategist: picks a tone per debtor and writes the "why" card.

Rule-based and explainable. Every decision cites evidence: invoice age,
Promise Reliability Score, open dispute, and recalled relationship memory.
"""
from __future__ import annotations

from ..fmt import inr

from datetime import date

from ..memory import RelationshipMemory
from ..promises import reliability_score
from ..schemas import Debtor, Decision, Invoice, Promise, Tone
from .negotiator import HARDSHIP_RE

HARDSHIP_WORDS = ("lost", "father", "husband", "death", "illness", "hospital",
                  "gently", "struggling", "tabiyat")
FORMAL_MIN_DAYS = 45          # MSMED Act: 45 days after acceptance
FORMAL_MIN_AMOUNT = 25_000
SILENCE_DAYS = 5              # no reply this long after our last message


def decide(debtor: Debtor, invoices: list[Invoice], promises: list[Promise],
           today: date, memory: RelationshipMemory | None = None,
           msmed_eligible: bool = True, silent_days: int | None = None,
           formal_sent_on: date | None = None) -> Decision:
    open_inv = [i for i in invoices if i.debtor_id == debtor.id and i.outstanding > 0]
    mine = [p for p in promises if p.debtor_id == debtor.id]
    prs = reliability_score(mine)
    ev: list[str] = []

    if not open_inv:
        return Decision(debtor.id, Tone.PAUSE, "Nothing outstanding.", needs_owner_approval=False)

    total = sum(i.outstanding for i in open_inv)
    days_over = max((today - i.due_on).days for i in open_inv)
    ev.append(f"Outstanding Rs {inr(total)}, oldest {days_over} days past due")
    ev.append(f"Promise reliability {prs:.2f} ({len(mine)} promises on record)")

    recalled = memory.recall(debtor.id, "payment difficulty or dispute", k=3) if memory else []
    notes = list(dict.fromkeys(list(debtor.notes) + recalled))   # unique, in order
    ev.extend(f"Memory: {n}" for n in notes[:4])
    text = " ".join(notes).lower()

    # 1. Dispute: pause only the disputed amount; others could still be chased.
    disputed = [i for i in open_inv if i.disputed]
    if disputed:
        amt = sum(i.outstanding for i in disputed)
        ev.append(f"Disputed: {', '.join(i.id for i in disputed)} (Rs {inr(amt)})")
        return Decision(debtor.id, Tone.PAUSE,
                        f"{debtor.name} disputes {', '.join(i.id for i in disputed)}. "
                        "Pause that amount and resolve the claim first.", ev)

    # 2. Ghosting: the owner decides. Checked before hardship because a silent debtor
    #    with a hardship hint still needs a person, not a message. Nothing is sent either way.
    if silent_days is not None and silent_days >= SILENCE_DAYS:
        ev.append(f"No reply for {silent_days} days since our last message")
        return Decision(debtor.id, Tone.ESCALATE,
                        f"{debtor.name} has gone quiet for {silent_days} days after our message. "
                        "Another reminder won't help; a personal call might.", ev)
    if "up calls" in text or "not responding" in text:
        return Decision(debtor.id, Tone.ESCALATE,
                        f"{debtor.name} is not responding on Rs {inr(total)}. Owner should decide.", ev)

    # 3. Hardship: never pressure.
    # the reply reader's grief / illness / disaster words too (Hinglish, Devanagari, Tamil): an owner's note like
    # "Ramesh bimaar hai" must pause him as surely as "hospital"
    if any(w in text for w in HARDSHIP_WORDS) or HARDSHIP_RE.search(text):
        return Decision(debtor.id, Tone.PAUSE,
                        f"Signs of hardship for {debtor.name}. Go gently; owner to call personally.", ev)

    # 4. Repeat promise-breaker, long overdue: formal rung (owner must send).
    if msmed_eligible and prs < 0.4 and days_over >= FORMAL_MIN_DAYS and total >= FORMAL_MIN_AMOUNT:
        if formal_sent_on:                    # a legal notice goes once; repeating it is pressure, not process
            ev.append(f"Formal notice already sent on {formal_sent_on:%d %b}")
            return Decision(debtor.id, Tone.FIRM,
                            f"Formal notice already sent on {formal_sent_on:%d %b}. A firm follow-up, "
                            "not a second notice; next legal step is the owner's call.", ev)
        return Decision(debtor.id, Tone.FORMAL,
                        f"Broke most promises (score {prs:.2f}) and {days_over} days overdue. "
                        "MSMED Act notice is possible; only the owner can send it.", ev)

    # 5. Pays in parts: offer a plan.
    if "in parts" in text or "instal" in text:
        return Decision(debtor.id, Tone.PLAN,
                        f"{debtor.name} pays in parts. Offer a clear instalment plan.", ev)

    # 6. Reliable, long relationship: stay warm.
    if prs >= 0.6 or debtor.relationship_years >= 10 and prs >= 0.5:
        return Decision(debtor.id, Tone.WARM,
                        f"Good history ({debtor.relationship_years} years, score {prs:.2f}). "
                        "A soft nudge is enough.", ev)

    # 7. Default: firm with a date.
    return Decision(debtor.id, Tone.FIRM,
                    f"Score {prs:.2f}, {days_over} days overdue. Ask for a specific date.", ev)
