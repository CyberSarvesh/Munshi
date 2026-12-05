import pytest

from munshi import mock_data as m
from munshi.agents import credit_gate as cg


def gate(debtor_id, amount):
    d = next(x for x in m.DEBTORS if x.id == debtor_id)
    return cg.evaluate(d, m.INVOICES, m.PROMISES, amount, m.TODAY)


@pytest.mark.parametrize("debtor_id", ["d2", "d3", "d4", "d6"])
def test_gate_holds_risky_debtors(debtor_id):
    assert gate(debtor_id, 10000).verdict == cg.Verdict.HOLD


def test_gate_allows_small_order_for_good_debtor():
    r = gate("d5", 20000)
    assert r.verdict == cg.Verdict.ALLOW and r.limit == 20000


def test_gate_limits_large_order():
    r = gate("d5", 500000)
    assert r.verdict == cg.Verdict.LIMIT and 0 < r.limit < 500000
