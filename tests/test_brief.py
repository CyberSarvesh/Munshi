from datetime import timedelta

from munshi import brief, mock_data as m
from munshi.agents.strategist import decide
from munshi.schemas import Payment, Tone


def make(payments=()):
    decisions = [decide(d, m.INVOICES, m.PROMISES, m.TODAY) for d in m.DEBTORS]
    return brief.build(m.TODAY, m.DEBTORS, m.INVOICES, m.PROMISES, list(payments), decisions)


def test_paid_today_listed_and_old_ignored():
    new = Payment("x", 5000, m.TODAY, "RAMESH K", "d1")
    old = Payment("y", 9000, m.TODAY - timedelta(days=3), "X", "d2")
    assert make([new, old]).paid == [("Ramesh Kumar", 5000)]


def test_chase_and_owner_only_split():
    b = make()
    assert {d.debtor_id for d in b.chase} == {"d1", "d5"}
    assert {d.debtor_id for d in b.owner_only} == {"d2", "d3", "d4", "d6"}
    assert all(d.tone in (Tone.WARM, Tone.FIRM, Tone.PLAN) for d in b.chase)


def test_total_outstanding():
    assert make().total_outstanding == sum(i.outstanding for i in m.INVOICES)


def test_expected_week_is_weighted():
    b = make()
    assert 0 < b.expected_week <= 15000   # only d5's open Rs 15,000 promise is in window


def test_render_numbers_chase_items():
    text = brief.render(make(), m.DEBTORS)
    assert "1. Ramesh Kumar" in text and "2. Lakshmi Iyer" in text
    assert "no message sent" in text
