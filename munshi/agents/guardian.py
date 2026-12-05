"""Guardian: blocks threatening, shaming, abusive or legally risky drafts.

Runs on every outgoing draft. A blocked draft never reaches the owner as sendable.
Production: add an SIE content-safety model on top of these rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..schemas import Decision, Tone

RULES: list[tuple[str, str]] = [
    ("threat", r"\b(dhamki|dhamkaa|dekh lena|barbaad|jaan se|bura hoga|anjaam|"
               r"police|thana|jail|jel|goonde|goondey|gunda|threat|or else|will destroy)\b"),
    ("shaming", r"\b(sabko bata|bazaar mein|mohalle mein|badnaam|beizzat|izzat utar|"
                r"naam kharab|expose|shame|defaulter list|chor|dhokebaaz|fraud)\b"),
    ("third_party", r"\b(tumhare (ghar|bete|beti|biwi|bhai|boss|malik)|family ko|"
                    r"(bete|beti|biwi|bhai|boss|malik|padosi\w*|ghar wal\w*|rishtedar\w*) ko\b|"
                    r"your (family|wife|son|employer|boss)|neighbours?|padosi)\b"),
    ("abuse", r"\b(saala|kamina|harami|bewakoof|idiot|stupid|bastard)\b"),
    ("fake_legal", r"\b(court (mein|me) (ghaseet|le jaa)|fir|warrant|arrest|attach(ment)?|"
                   r"case dar?j|criminal case|420)\b"),
]


@dataclass
class GuardResult:
    ok: bool
    violations: list[str] = field(default_factory=list)


def check(text: str, tone: Tone | None = None, owner_approved: bool = False) -> GuardResult:
    t = text.lower()
    found = [name for name, pat in RULES if re.search(pat, t)]
    # A formal MSMED notice may cite the statute, but only the owner may send it.
    if tone == Tone.FORMAL and not owner_approved:
        found.append("formal_needs_owner")
    # Never send a message to pressure someone marked pause.
    if tone == Tone.PAUSE and text.strip():
        found.append("contact_while_paused")
    return GuardResult(not found, found)


def apply(decision: Decision, owner_approved: bool = False) -> Decision:
    """Check the decision's draft; on violation, block it and force owner review."""
    res = check(decision.draft, decision.tone, owner_approved)
    if not res.ok:
        decision.blocked_by_guardian = ", ".join(res.violations)
        decision.needs_owner_approval = True
    return decision
