"""Reader: turns khata photos, GST invoices and WhatsApp chat exports into ledger data.

Photo -> SIE OCR (markdown) -> parsers below. The parsers work on plain text,
so they are testable offline and also accept pasted text.
Anything uncertain gets `needs_review=True`: the owner confirms, we never guess.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

from .. import sie
from ..promises import extract_promise, parse_amount
from ..schemas import Debtor, Invoice, Promise

GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
GST_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
PAYMENT_WORDS = ("jama", "received", "recd", "mila", "mile", "paid", "cr", "credit", "aaya", "cash")
CREDIT_WORDS = ("udhaar", "udhar", "baaki", "baki", "diya", "dr", "debit", "bakaya")
AMOUNT_RE = re.compile(r"(?:rs\.?|inr|₹)?\s?(\d[\d,]*(?:\.\d{1,2})?)\s?(?:/-|/=)?", re.I)
DATE_NUM_RE = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b")
DATE_TXT_RE = re.compile(r"\b(\d{1,2})\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s*(\d{2,4})?", re.I)
WA_LINE_RE = re.compile(
    r"^\[?(\d{1,2}/\d{1,2}/\d{2,4}),?\s+(\d{1,2}:\d{2}(?:\s?[ap]m)?)\]?\s*[-\u2013]?\s*([^:]+?):\s(.*)$", re.I)


@dataclass
class LedgerEntry:
    name: str
    amount: float
    on: date | None
    kind: str                        # "credit" (udhaar given) | "payment" (money received)
    raw: str
    debtor_id: str | None = None
    needs_review: bool = False


@dataclass
class InvoiceRead:
    invoice_no: str | None = None
    gstin: str | None = None
    gstin_valid: bool = False
    issued_on: date | None = None
    total: float | None = None
    buyer: str | None = None
    needs_review: bool = True
    raw: str = ""


@dataclass
class ChatMessage:
    on: date
    sender: str
    text: str


@dataclass
class ReadResult:
    entries: list[LedgerEntry] = field(default_factory=list)
    invoice: InvoiceRead | None = None
    messages: list[ChatMessage] = field(default_factory=list)
    promises: list[Promise] = field(default_factory=list)


# ---------------------------------------------------------------- helpers
def parse_date(text: str, default_year: int) -> date | None:
    m = DATE_NUM_RE.search(text)
    try:
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return date(y + 2000 if y < 100 else y, mo, d)
        m = DATE_TXT_RE.search(text)
        if m:
            y = int(m.group(3)) if m.group(3) else default_year
            return date(y + 2000 if y < 100 else y, MONTHS[m.group(2).lower()[:3]], int(m.group(1)))
    except ValueError:
        return None
    return None


def valid_gstin(g: str) -> bool:
    """Structure + state code check. (The checksum digit is not verified here.)"""
    return bool(GSTIN_RE.fullmatch(g)) and g[:2] in GST_STATE_CODES


def match_debtor(name: str, debtors: list[Debtor], threshold: float = 0.6) -> tuple[str | None, float]:
    """Fuzzy name match against name, shop and UPI aliases. Below threshold -> None."""
    n = re.sub(r"\b(ji|bhai|sahab|saheb|shri|mr|mrs)\b", "", name.lower()).strip()
    best, score = None, 0.0
    for d in debtors:
        for cand in [d.name, d.shop, *d.upi_aliases]:
            c = re.sub(r"\b(ji|bhai|sahab|saheb|shri|mr|mrs)\b", "", cand.lower()).strip()
            s = max(SequenceMatcher(None, n, c).ratio(),
                    0.9 if n and (n in c or c in n) and len(n) >= 4 else 0.0)
            if s > score:
                best, score = d.id, s
    return (best, round(score, 2)) if score >= threshold else (None, round(score, 2))


# ---------------------------------------------------------------- khata
def parse_khata(text: str, debtors: list[Debtor] | None = None,
                default_year: int = 2026) -> list[LedgerEntry]:
    """One entry per line: '<name> <amount> [jama|udhaar] [date]'. Header and total lines are skipped."""
    out: list[LedgerEntry] = []
    for line in text.splitlines():
        raw = line.strip(" |*#-\t")
        if not raw or re.search(r"\b(total|grand|balance|kul)\b", raw, re.I):
            continue
        on = parse_date(raw, default_year)
        body = DATE_NUM_RE.sub(" ", raw)
        body = DATE_TXT_RE.sub(" ", body)
        amounts = [(m.start(), m.group(1)) for m in AMOUNT_RE.finditer(body)
                   if float(m.group(1).replace(",", "")) >= 10]
        if not amounts:
            continue
        pos, amt_s = amounts[0]
        amount = float(amt_s.replace(",", ""))
        name = re.sub(r"[|:\-=]+", " ", body[:pos])
        name = re.sub(r"\b(rs|inr)\b\.?|₹", "", name, flags=re.I).strip()
        if len(name) < 2:
            continue
        lower = body.lower()
        is_pay = any(re.search(rf"\b{w}\b", lower) for w in PAYMENT_WORDS)
        is_credit = any(re.search(rf"\b{w}\b", lower) for w in CREDIT_WORDS)
        kind = "payment" if is_pay and not is_credit else "credit"
        e = LedgerEntry(name, amount, on, kind, raw)
        e.needs_review = on is None or (is_pay == is_credit)   # no date, or direction unclear
        if debtors:
            e.debtor_id, conf = match_debtor(name, debtors)
            e.needs_review = e.needs_review or e.debtor_id is None
        out.append(e)
    return out


def entries_to_invoices(entries: list[LedgerEntry], credit_days: int = 30) -> list[Invoice]:
    """Credit entries with a known debtor become invoices. Payments are returned separately by the caller."""
    from datetime import timedelta
    out = []
    for n, e in enumerate(x for x in entries if x.kind == "credit" and x.debtor_id and x.on):
        out.append(Invoice(f"KH-{n + 1:03d}", e.debtor_id, e.amount, e.on,
                           e.on + timedelta(days=credit_days), note="from khata"))
    return out


# ---------------------------------------------------------------- invoice
def parse_invoice(text: str, default_year: int = 2026) -> InvoiceRead:
    r = InvoiceRead(raw=text)
    g = GSTIN_RE.search(text.upper())
    if g:
        r.gstin, r.gstin_valid = g.group(1), valid_gstin(g.group(1))
    m = (re.search(r"(?:invoice|inv|bill)[ \t]*(?:no\.?|number|#)[ \t]*[:\-]?[ \t]*([A-Z0-9][A-Z0-9/\-]{2,})", text, re.I)
         or re.search(r"\b(INV-\d+)\b", text, re.I))
    if m:
        r.invoice_no = m.group(1).strip("-/")
    r.issued_on = parse_date(text, default_year)

    totals = re.findall(r"(?:grand\s*total|total\s*amount|net\s*payable|amount\s*payable|total)"
                        r"[^\d\n]{0,15}([\d,]+(?:\.\d{1,2})?)", text, re.I)
    if totals:
        r.total = float(totals[-1].replace(",", ""))     # last 'total' is usually the grand total
    b = re.search(r"(?:bill(?:ed)?\s*to|buyer|customer|sold\s*to|party)\s*[:\-]?\s*([^\n]+)", text, re.I)
    if b:
        r.buyer = b.group(1).strip(" |*")
    r.needs_review = not (r.invoice_no and r.total and r.issued_on and r.gstin_valid)
    return r


# ---------------------------------------------------------------- WhatsApp
def parse_whatsapp(text: str, owner_names: tuple[str, ...] = ("me", "you", "owner")) -> list[ChatMessage]:
    """Parses the standard WhatsApp export format. Multi-line messages are joined."""
    msgs: list[ChatMessage] = []
    for line in text.splitlines():
        m = WA_LINE_RE.match(line.strip())
        if m:
            d = parse_date(m.group(1), 2026)
            if d:
                msgs.append(ChatMessage(d, m.group(3).strip(), m.group(4).strip()))
                continue
        if msgs and line.strip():
            msgs[-1].text += " " + line.strip()
    return msgs


def promises_from_chat(msgs: list[ChatMessage], debtor_id: str,
                       owner_names: tuple[str, ...] = ("me", "you", "owner")) -> list[Promise]:
    """Promises made by the debtor (not the owner), dated from the message day."""
    out = []
    for m in msgs:
        if m.sender.lower() in owner_names:
            continue
        p = extract_promise(debtor_id, m.text, m.on)
        if p and re.search(r"(dunga|dungi|bhej|karunga|karungi|pakka|will pay|pay)", m.text, re.I):
            out.append(p)
    return out


# ---------------------------------------------------------------- entry point
def read_image(path: str | Path, kind: str, debtors: list[Debtor] | None = None) -> ReadResult:
    """OCR an image (kind: 'khata' | 'invoice') and parse it. Offline returns an empty result."""
    p = Path(path)
    text = sie.ocr(p.read_bytes(), p.suffix.lstrip(".").lower() or "png")
    return read_text(text, kind, debtors)


def read_text(text: str, kind: str, debtors: list[Debtor] | None = None) -> ReadResult:
    if kind == "khata":
        return ReadResult(entries=parse_khata(text, debtors))
    if kind == "invoice":
        return ReadResult(invoice=parse_invoice(text))
    if kind == "whatsapp":
        return ReadResult(messages=parse_whatsapp(text))
    raise ValueError(f"unknown kind: {kind}")
