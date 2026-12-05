"""Hinglish mock dataset: six debtor personas, invoices, promise history, bank SMS, replies."""
from __future__ import annotations

from datetime import date, timedelta

from .schemas import Debtor, Invoice, Promise

TODAY = date(2026, 12, 5)


def _d(days_ago: int) -> date:
    return TODAY - timedelta(days=days_ago)


DEBTORS = [
    Debtor("d1", "Ramesh Kumar", "Kumar General Store", "Pune", "hinglish", "+919800000001",
           ["RAMESH K", "RAMESH KUMAR"], 12,
           ["Always pays, just a few days late", "Pays on the 10th after his own collections"]),
    Debtor("d2", "Sharma ji", "Sharma Traders", "Delhi", "hinglish", "+919800000002",
           ["SHARMA TRADERS", "R SHARMA"], 15,
           ["Always has an excuse: market slow", "Promised 4 times, kept 1"]),
    Debtor("d3", "Anil Patil", "Patil Agro", "Nashik", "mr", "+919800000003",
           ["ANIL PATIL"], 8,
           ["Disputes short supply on invoice INV-303", "Pays after harvest"]),
    Debtor("d4", "Vikram Singh", "Singh Electricals", "Jaipur", "hi", "+919800000004",
           ["VIKRAM SINGH"], 3,
           ["Stopped picking up calls two weeks ago"]),
    Debtor("d5", "Lakshmi Iyer", "Iyer Stores", "Chennai", "ta", "+919800000005",
           ["LAKSHMI IYER", "K IYER"], 10,
           ["Pays in parts, never the full amount at once"]),
    Debtor("d6", "Meena Gupta", "Gupta Kirana", "Lucknow", "hinglish", "+919800000006",
           ["MEENA GUPTA"], 20,
           ["Lost her husband in October, go gently", "Son Rohit handles payments now"]),
]

INVOICES = [
    Invoice("INV-101", "d1", 42000, _d(50), _d(20), 0, note="Rice and dal"),
    Invoice("INV-202", "d2", 85000, _d(120), _d(90), 0, note="Bulk oil"),
    Invoice("INV-303", "d3", 60000, _d(70), _d(40), 0, disputed=True, note="Short supply claimed"),
    Invoice("INV-404", "d4", 120000, _d(100), _d(70), 0, note="Wires and switches"),
    Invoice("INV-505", "d5", 50000, _d(45), _d(15), 20000, note="Partly paid"),
    Invoice("INV-606", "d6", 30000, _d(60), _d(30), 0, note="Flour and sugar"),
]

# kept: True/False for closed promises, None for open
PROMISES = [
    Promise("d1", 42000, _d(25), _d(30), "10 tareekh ko pakka", False),
    Promise("d1", 30000, _d(150), _d(155), "Friday tak bhej dunga", True),
    Promise("d1", 25000, _d(240), _d(245), "kal pakka", True),
    Promise("d2", 85000, _d(60), _d(65), "Diwali ke baad pakka", False),
    Promise("d2", 85000, _d(40), _d(45), "agle hafte pakka", False),
    Promise("d2", 85000, _d(15), _d(20), "mahine ke end tak", False),
    Promise("d2", 40000, _d(200), _d(205), "Friday tak", True),
    Promise("d5", 20000, _d(10), _d(15), "kuch paisa bhej dungi", True),
    Promise("d5", 15000, _d(-2), _d(8), "agle hafte aur dungi", None),
]

# Free-text notes per debtor are in Debtor.notes; extra memory items:
MEMORY = [
    ("d3", "Anil says only 90 bags arrived against 100 invoiced", "message"),
    ("d4", "Shop shutter was down on last visit, neighbours say he is struggling", "event"),
    ("d6", "Owner attended the bhog ceremony in October", "event"),
]

BANK_SMS = [
    "UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 04-12-2026",
    "NEFT CR SHARMA TRADERS Rs 15000 05-DEC-26",
    "UPI/CR/998877/K IYER/SBI Rs 10000.00",
]

REPLIES = [
    ("d1", "Bhai 10 tareekh ko pakka bhej dunga", "promise_to_pay"),
    ("d2", "Market bahut slow hai, thoda wait karo", "excuse"),
    ("d3", "Maal kam aaya tha, pehle woh dekho", "dispute"),
    ("d5", "Abhi 10 hazaar bhej rahi hoon, baaki baad mein", "partial_payment"),
    ("d6", "Rohit dekh raha hai, thoda time chahiye, tabiyat theek nahi", "hardship"),
    ("d1", "Bhej diya kal UPI se", "paid_claim"),
    ("d5", "20 hazaar ka aur maal bhej do udhaar pe", "new_order"),
]
