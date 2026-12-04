"""Core data types shared by every Munshi agent."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional


class Intent(str, Enum):
    PROMISE_TO_PAY = "promise_to_pay"
    PARTIAL_PAYMENT = "partial_payment"
    PAID_CLAIM = "paid_claim"          # "bhej diya" - needs reconciliation check
    DISPUTE = "dispute"                # "maal kharab tha", wrong rate, short supply
    HARDSHIP = "hardship"              # genuine cash crunch, illness, death
    EXCUSE = "excuse"                  # vague stalling
    NEW_ORDER = "new_order"            # wants more goods on credit
    OTHER = "other"


class Tone(str, Enum):
    WARM = "warm"            # relationship first, soft nudge
    FIRM = "firm"            # clear ask, specific date
    PLAN = "plan"            # offer instalments
    FORMAL = "formal"        # MSMED-Act-aware notice (owner approval mandatory)
    PAUSE = "pause"          # don't contact (dispute / hardship / festival)
    ESCALATE = "escalate"    # hand to the owner


@dataclass
class Invoice:
    id: str
    debtor_id: str
    amount: float
    issued_on: date
    due_on: date
    paid: float = 0.0
    disputed: bool = False
    note: str = ""

    @property
    def outstanding(self) -> float:
        return round(self.amount - self.paid, 2)


@dataclass
class Promise:
    debtor_id: str
    amount: Optional[float]
    due_on: date
    made_on: date
    source_text: str
    kept: Optional[bool] = None   # None = still open


@dataclass
class Debtor:
    id: str
    name: str
    shop: str
    city: str
    language: str                 # hi, hinglish, mr, ta, gu ...
    phone: str
    upi_aliases: list[str] = field(default_factory=list)
    relationship_years: int = 0
    notes: list[str] = field(default_factory=list)   # relationship memory, human-readable


@dataclass
class Payment:
    raw: str                      # the bank / UPI SMS text
    amount: float
    received_on: date
    payer_text: str               # e.g. "RAMESH K" from the SMS
    matched_debtor: Optional[str] = None
    match_confidence: float = 0.0


@dataclass
class Decision:
    debtor_id: str
    tone: Tone
    reason: str                   # the "why" card shown to the owner
    evidence: list[str] = field(default_factory=list)
    draft: str = ""
    needs_owner_approval: bool = True
    blocked_by_guardian: Optional[str] = None
