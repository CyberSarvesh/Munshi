"""Promises close on their own, silence is noticed, a legal notice goes once, and the Gym has a baseline."""
import copy
from datetime import timedelta

from munshi import gym
from munshi import mock_data as m
from munshi.pipeline import Pipeline
from munshi.schemas import Promise, Tone


def _pipe():
    return Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), copy.deepcopy(m.PROMISES), "T")


def test_promise_kept_when_money_arrives():
    p = _pipe()
    p.promises.append(Promise("d1", None, m.TODAY + timedelta(days=5), m.TODAY, "10 tareekh ko"))
    p.ingest_sms("Rs 42000.00 credited by UPI/CR/412345/RAMESH K", m.TODAY + timedelta(days=2))
    closed = p.close_promises(m.TODAY + timedelta(days=2))
    assert [(c.debtor_id, c.kept) for c in closed] == [("d1", True)]


def test_promise_broken_after_grace_day_and_shown_in_brief():
    p = _pipe()
    due = m.TODAY + timedelta(days=2)                    # Lakshmi's open promise is due 7 Dec
    assert not p.close_promises(due + timedelta(days=1))  # grace day: still open
    b, text, _ = p.morning(due + timedelta(days=2))
    assert b.broken == [("Lakshmi Iyer", 15000)]
    assert "Vaada toota" in text


def test_partial_payment_below_promised_amount_does_not_count_as_kept():
    p = _pipe()
    p.ingest_sms("Rs 5000.00 credited by UPI/CR/998877/K IYER", m.TODAY + timedelta(days=1))
    assert not [c for c in p.close_promises(m.TODAY + timedelta(days=1)) if c.debtor_id == "d5"]


def test_silence_after_our_message_escalates_to_owner():
    p = _pipe()
    p.record_sent("d1", m.TODAY)
    decs = {d.debtor_id: d for d in p.decisions(m.TODAY + timedelta(days=5))}
    assert decs["d1"].tone == Tone.ESCALATE and "quiet for 5 days" in decs["d1"].reason
    p.handle_reply("d1", "Bhai 15 tareekh ko pakka", m.TODAY + timedelta(days=5))
    assert p.silent_days("d1", m.TODAY + timedelta(days=6)) is None


def test_formal_notice_goes_only_once():
    p = _pipe()
    first = {d.debtor_id: d for d in p.decisions(m.TODAY)}["d2"]
    assert first.tone == Tone.FORMAL
    p.record_sent("d2", m.TODAY, Tone.FORMAL)
    p.handle_reply("d2", "dekhte hain", m.TODAY)          # replied, so not silence
    again = {d.debtor_id: d for d in p.decisions(m.TODAY + timedelta(days=3))}["d2"]
    assert again.tone == Tone.FIRM and "already sent" in again.reason


def test_gym_baseline_recovers_no_more_and_hurts_more():
    r = gym.compare()
    me, bot = r["munshi"], r["reminder_bot"]
    assert me.recovery_rate >= bot.recovery_rate
    assert me.messages_sent < bot.messages_sent
    assert me.sensitive_contacts == 0 and bot.sensitive_contacts > 0
    assert me.relationship_score > bot.relationship_score


def test_demo_week_later_closes_loops_and_only_thanks_on_its_own():
    from munshi.demo.session import DemoSession
    s = DemoSession()
    s.owner_text("sharma")
    s.owner_text("APPROVE")                               # formal notice to Sharma ji on 5 Dec
    sent_before = {d: len(c) for d, c in s.debtor_chats.items()}
    s.fast_forward()
    week = s.owner_chat[-2]["text"]
    assert week.startswith("📅 **Ek hafta baad**")
    assert "Lakshmi ji ne 07 Dec ka vaada **nibhaya**" in week
    assert "Sharma ji: 5 din se jawab nahi" in week
    new = {d: c[sent_before[d]:] for d, c in s.debtor_chats.items()}
    assert [d for d, c in new.items() if c] == ["d5"]      # only Lakshmi's thank-you went out
    assert "Dhanyavaad" in new["d5"][0]["text"]
    assert "Aaj ka Hisaab* - 12 Dec" in s.owner_chat[-1]["text"]
    assert s.state()["day"] == "Sat 12 Dec"


def test_no_formal_notice_when_supplier_is_not_an_eligible_mse():
    p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), copy.deepcopy(m.PROMISES), "T",
                 msmed_eligible=False)
    assert all(d.tone != Tone.FORMAL for d in p.decisions(m.TODAY))
    assert {d.debtor_id: d for d in _pipe().decisions(m.TODAY)}["d2"].tone == Tone.FORMAL
