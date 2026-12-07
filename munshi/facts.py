"""Facts in a debtor's reply: which invoice, how much money, who.

One SIE `extract` call (GLiNER, zero-shot NER, multilingual) per reply that needs facts:
a dispute (which invoice?), a paid claim (how much, on which bill?) and a new order (how much?).

What each source is trusted for, measured on our replies (6 Dec):
  * GLiNER finds invoice references ("INV-505", "bill no 303") and people and shops ("Pappu bhai",
    "Sharma Traders", "Suresh") well, also inside Hindi, Marathi and Tamil sentences.
  * GLiNER misses Hinglish money ("20 hazaar"), so money also comes from a rule: a number counts as money
    only with a money mark (Rs, ₹, hazaar, k, lakh) or when it is 1,000 or more. "30 bag" is never ₹30.
Offline there is no NER: only the invoice and money rules run, and no people are found.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import sie
from .schemas import Invoice

LABELS = ["invoice number", "amount", "person", "shop"]
MIN_SCORE = 0.5
NOT_A_NAME = {"bhai", "ji", "sir", "sahab", "saheb", "bhaiya", "seth", "boss", "madam", "didi",
              # pronouns GLiNER sometimes tags as people ("aapne do baar charge kiya")
              "aap", "aapne", "aapka", "aapki", "aapko", "main", "maine", "mera", "meri", "hum", "humne",
              "tum", "tumne", "you", "i", "me", "we", "he", "she", "woh", "wo", "unhone", "usne"}

_INV_RE = re.compile(r"\b(?:inv(?:oice)?|bill|challan)\s*(?:no\.?|number|#)?\s*[-:]?\s*(\d{2,6})\b", re.I)
_MONEY_RE = re.compile(
    r"(?:(?:rs\.?|inr|₹)\s?(?P<a>\d[\d,]*(?:\.\d+)?)\s*(?:(?P<ua>k|hazaar|hazar|hajar|lakh)|(?P<ud>हज़ार|हजार|लाख))?)"
    r"|(?:(?P<b>\d[\d,]*(?:\.\d+)?)\s*(?P<ub>k|hazaar|hazar|hajar|हज़ार|हजार|lakh|लाख)\b)"
    r"|(?P<c>\b\d{1,3}(?:,\d{2,3})+\b|\b\d{4,7}\b)",
    re.I)
_UNIT = {"k": 1_000, "hazaar": 1_000, "hazar": 1_000, "hajar": 1_000, "हज़ार": 1_000, "हजार": 1_000,
         "lakh": 1_00_000, "लाख": 1_00_000}


@dataclass
class Facts:
    invoice_refs: list[str] = field(default_factory=list)     # as written: "INV-505", "bill no 303"
    amounts: list[float] = field(default_factory=list)        # rupees
    people: list[str] = field(default_factory=list)
    shops: list[str] = field(default_factory=list)
    source: str = "rules"                                     # "sie+rules" when GLiNER ran

    def summary(self) -> str:
        bits = ([f"invoice {', '.join(self.invoice_refs)}"] if self.invoice_refs else []) + \
               ([f"₹{', ₹'.join(f'{a:,.0f}' for a in self.amounts)}"] if self.amounts else []) + \
               ([f"person {', '.join(self.people)}"] if self.people else []) + \
               ([f"shop {', '.join(self.shops)}"] if self.shops else [])
        return "; ".join(bits) or "nothing specific"


def money(text: str) -> list[float]:
    """Rupee amounts in `text`. Years (1900-2100) without a money mark are not money."""
    out: list[float] = []
    for m in _MONEY_RE.finditer(text):
        raw = m.group("a") or m.group("b") or m.group("c")
        unit = (m.group("ua") or m.group("ud") or m.group("ub") or "").lower()
        try:
            val = float(raw.replace(",", "")) * _UNIT.get(unit, 1)
        except ValueError:
            continue
        if m.group("c") and 1900 <= val <= 2100:
            continue
        if val >= 100 and val not in out:
            out.append(val)
    return out


def read(text: str) -> Facts:
    f = Facts(invoice_refs=[m.group(0).strip() for m in _INV_RE.finditer(text)],
              amounts=money(_INV_RE.sub(" ", text)))          # "bill no 1203" is not ₹1,203
    if not sie.is_live():
        return f
    f.source = "sie+rules"
    for e in sie.extract_entities(text, LABELS):
        if e.get("score", 0) < MIN_SCORE:
            continue
        span, label = e["text"].strip(), e["label"]
        if label == "invoice number" and re.search(r"\d", span) and span not in f.invoice_refs:
            f.invoice_refs.append(span)
        elif label == "amount":
            for v in money(span) or ([float(span.replace(",", ""))] if re.fullmatch(r"\d[\d,]*", span) else []):
                if v >= 100 and v not in f.amounts:
                    f.amounts.append(v)
        elif label == "person" and span.lower() not in NOT_A_NAME and span not in f.people:
            f.people.append(span)
        elif label == "shop" and span not in f.shops:
            f.shops.append(span)
    return f


def which_invoice(f: Facts, invoices: list[Invoice]) -> tuple[Invoice | None, str]:
    """The invoice a reply is about: named by number first, then by an amount that equals it. (None, why) if neither."""
    for ref in f.invoice_refs:
        digits = re.findall(r"\d+", ref)
        for inv in invoices:
            if digits and digits[-1] in re.findall(r"\d+", inv.id):
                return inv, f"named {ref}"
    for amt in f.amounts:
        for inv in invoices:
            if abs(inv.amount - amt) < 1 or abs(inv.outstanding - amt) < 1:
                return inv, f"amount ₹{amt:,.0f} matches"
    return None, "no invoice named"
