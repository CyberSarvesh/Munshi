import copy

from munshi import mock_data as m
from munshi.agents.credit_gate import Verdict
from munshi.pipeline import Pipeline
from munshi.schemas import Intent


def make():
    return Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES),
                    copy.deepcopy(m.PROMISES), "Test Traders")


def test_morning_brief_has_drafts_and_no_blocked_chase():
    b, text, decs = make().morning(m.TODAY)
    assert {d.debtor_id for d in b.chase} == {"d1", "d5"}
    assert all(d.draft for d in b.chase)
    assert all(not d.blocked_by_guardian for d in b.chase)
    assert "Aaj ka Hisaab" in text


def test_paused_and_escalated_get_no_draft():
    _, _, decs = make().morning(m.TODAY)
    by = {d.debtor_id: d for d in decs}
    assert by["d3"].draft == "" and by["d4"].draft == ""


def test_paid_debtor_not_chased():
    p = make()
    pay = p.ingest_sms("Rs 42000 credited by UPI/CR/412345/RAMESH K", m.TODAY)
    assert pay and pay.matched_debtor == "d1"
    b, _, _ = p.morning(m.TODAY)
    assert "d1" not in {d.debtor_id for d in b.chase}
    assert b.paid and b.paid[0][1] == 42000


def test_unparseable_sms_ignored():
    assert make().ingest_sms("OTP 1234", m.TODAY) is None


def test_promise_reply_saved():
    p = make()
    n = len(p.promises)
    out = p.handle_reply("d1", "Bhai 10 tareekh ko pakka bhej dunga", m.TODAY)
    assert out.promise and len(p.promises) == n + 1


def test_dispute_reply_pauses_invoice():
    p = make()
    out = p.handle_reply("d1", "Maal kharab tha, bill galat hai", m.TODAY)
    assert out.intent == Intent.DISPUTE
    assert next(i for i in p.invoices if i.id == "INV-101").disputed


def test_new_order_goes_through_gate():
    out = make().handle_reply("d5", "naya maal bhejo 20 hazaar ka order dena hai", m.TODAY)
    assert out.intent == Intent.NEW_ORDER
    assert out.gate and out.gate.verdict in (Verdict.ALLOW, Verdict.LIMIT, Verdict.HOLD)
