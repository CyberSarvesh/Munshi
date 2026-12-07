"""Facts in a reply (which invoice, how much, who). Offline: the rules, plus SIE extract faked by monkeypatch."""
from datetime import date

import pytest

from munshi import facts, sie
from munshi import mock_data as m
from munshi.agents import credit_gate
from munshi.demo.session import DemoSession
from munshi.pipeline import Pipeline
from munshi.schemas import Intent, Invoice


@pytest.mark.parametrize("text,want", [
    ("20 hazaar ka aur maal bhej do udhaar pe", [20000]),
    ("Rs 60,000 ka bill galat hai", [60000]),
    ("₹15000 ka maal aur chahiye", [15000]),
    ("abhi 1.5 lakh ka order", [150000]),
    ("इस बार भी उधार पर भेज दीजिए, 25 हज़ार का सामान", [25000]),
    ("abhi 30 bag aur bhej do", []),                     # a quantity, not money
    ("Please send another 15 cartons on credit", []),
    ("2026 mein naya order", []),                        # a year, not money
])
def test_money_rule(text, want):
    assert facts.money(text) == want


def test_invoice_number_is_not_money():
    f = facts.read("bill no 1203 mein rate galat hai")
    assert f.invoice_refs == ["bill no 1203"] and f.amounts == []


INVS = [Invoice("INV-505", "d5", 50000, date(2026, 10, 1), date(2026, 11, 1), 0),
        Invoice("INV-512", "d5", 18000, date(2026, 11, 1), date(2026, 12, 1), 0)]


def test_which_invoice_by_number_then_amount():
    assert facts.which_invoice(facts.read("INV-512 wala maal kam tha"), INVS)[0].id == "INV-512"
    assert facts.which_invoice(facts.read("bill no 512 galat hai"), INVS)[0].id == "INV-512"
    assert facts.which_invoice(facts.read("50,000 wale bill mein gadbad"), INVS)[0].id == "INV-505"
    assert facts.which_invoice(facts.read("maal kam aaya tha"), INVS) == (None, "no invoice named")


def test_offline_finds_no_people():
    assert facts.read("Suresh se baat karo").people == []


def test_live_extract_adds_people_and_invoice(monkeypatch):
    monkeypatch.setattr(sie, "is_live", lambda: True)
    monkeypatch.setattr(sie, "extract_entities", lambda text, labels: [
        {"label": "person", "text": "Suresh", "score": 0.95},
        {"label": "person", "text": "bhai", "score": 0.9},            # a form of address, not a name
        {"label": "shop", "text": "Sharma Traders", "score": 0.9},
        {"label": "invoice number", "text": "INV-202", "score": 0.85},
        {"label": "amount", "text": "85000", "score": 0.4},             # below MIN_SCORE: ignored
    ])
    f = facts.read("Sharma Traders ka INV-202 abhi baaki hai bhai, Suresh se baat karo")
    assert f.people == ["Suresh"] and f.shops == ["Sharma Traders"]
    assert f.invoice_refs == ["INV-202"] and f.amounts == [] and f.source == "sie+rules"


def _pipe(invoices):
    import copy
    return Pipeline(copy.deepcopy(m.DEBTORS), invoices, [], "Test Traders")


def test_dispute_pauses_the_named_invoice_not_the_oldest():
    invs = [Invoice(i.id, i.debtor_id, i.amount, i.issued_on, i.due_on, i.paid) for i in INVS]
    p = _pipe(invs)
    out = p.handle_reply("d5", "INV-512 ka maal kam aaya tha, pehle woh dekho", m.TODAY)
    assert out.intent == Intent.DISPUTE and out.invoice.id == "INV-512"
    assert [i.id for i in invs if i.disputed] == ["INV-512"]


def test_dispute_with_no_invoice_named_falls_back_to_oldest():
    invs = [Invoice(i.id, i.debtor_id, i.amount, i.issued_on, i.due_on, i.paid) for i in INVS]
    p = _pipe(invs)
    out = p.handle_reply("d5", "Maal kam aaya tha, pehle woh dekho", m.TODAY)
    assert out.invoice.id == "INV-505" and "oldest" in out.action


def test_order_without_money_is_not_zero_rupees():
    s = DemoSession()
    s.debtor_text("d1", "abhi 30 bag aur bhej do")
    card = s.owner_chat[-1]["text"]
    assert "amount nahi bataya" in card and "₹0" not in card


def test_order_scene_still_reads_twenty_thousand():
    s = DemoSession()
    s.debtor_text("d5", "20 hazaar ka aur maal bhej do udhaar pe")
    assert "₹20,000 aur chahiye" in s.owner_chat[-1]["text"]


def test_gate_with_no_amount_gives_the_ceiling():
    d1 = next(d for d in m.DEBTORS if d.id == "d1")
    g = credit_gate.evaluate(d1, [], [], 0.0, m.TODAY)
    assert g.verdict == credit_gate.Verdict.LIMIT and g.limit > 0 and "Amount not given" in g.reason
