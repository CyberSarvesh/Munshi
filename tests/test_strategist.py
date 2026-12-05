from datetime import timedelta

import pytest

from munshi import mock_data as m
from munshi.agents.strategist import decide
from munshi.schemas import Tone

EXPECTED = {
    "d1": Tone.WARM,
    "d2": Tone.FORMAL,
    "d3": Tone.PAUSE,
    "d4": Tone.ESCALATE,
    "d5": Tone.PLAN,
    "d6": Tone.PAUSE,
}


def run(debtor_id, **kw):
    d = next(x for x in m.DEBTORS if x.id == debtor_id)
    return decide(d, kw.pop("invoices", m.INVOICES), kw.pop("promises", m.PROMISES), m.TODAY, **kw)


@pytest.mark.parametrize("debtor_id,tone", EXPECTED.items())
def test_persona_tone(debtor_id, tone):
    assert run(debtor_id).tone == tone


def test_every_decision_has_reason_and_evidence():
    for d in m.DEBTORS:
        r = run(d.id)
        assert r.reason and r.evidence


def test_nothing_outstanding_pauses_without_approval():
    paid = [i for i in m.INVOICES if i.id != "INV-101"]
    r = run("d1", invoices=paid)
    assert r.tone == Tone.PAUSE and not r.needs_owner_approval


def test_formal_requires_msmed_eligibility():
    assert run("d2", msmed_eligible=False).tone != Tone.FORMAL


def test_formal_needs_enough_days_overdue():
    young = [i for i in m.INVOICES]
    inv = next(i for i in young if i.id == "INV-202")
    inv.due_on = m.TODAY - timedelta(days=10)
    try:
        assert run("d2", invoices=young).tone == Tone.FIRM
    finally:
        inv.due_on = m.TODAY - timedelta(days=90)


def test_dispute_beats_everything():
    assert run("d3").tone == Tone.PAUSE
    assert "INV-303" in run("d3").reason


def test_formal_is_owner_approved():
    assert run("d2").needs_owner_approval
