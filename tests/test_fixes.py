from datetime import date, timedelta

import pytest

from munshi import gym, mock_data as m
from munshi.agents import guardian, negotiator, reconciler
from munshi.pipeline import Pipeline
from munshi.schemas import Intent, Tone


@pytest.mark.parametrize("sms,payer,amount", m.BANK_SMS and [
    (m.BANK_SMS[0], "RAMESH K", 42000.0),
    (m.BANK_SMS[1], "SHARMA TRADERS", 15000.0),
    (m.BANK_SMS[2], "K IYER", 10000.0),
])
def test_mock_bank_sms_all_parse(sms, payer, amount):
    p = reconciler.parse_sms(sms, m.TODAY)
    assert p and p.payer_text == payer and p.amount == amount


def test_sms_date_is_read():
    assert reconciler.parse_sms(m.BANK_SMS[0], m.TODAY).received_on == date(2026, 12, 4)
    assert reconciler.parse_sms("Rs 42000.00 credited on 10-12-2026 by RAMESH K", m.TODAY).received_on == date(2026, 12, 10)
    assert reconciler.parse_sms(m.BANK_SMS[1], m.TODAY).received_on == date(2026, 12, 5)


@pytest.mark.parametrize("raw", ["OTP 1234", "Rs 500 debited to SHOP", "Your a/c balance Rs 5000"])
def test_non_credit_sms_ignored(raw):
    assert reconciler.parse_sms(raw, m.TODAY) is None


def test_guardian_blocks_bete_ko_bata():
    assert "third_party" in guardian.check("Aapke bete ko bata denge sab", Tone.FIRM).violations


def test_tabiyat_is_hardship():
    assert negotiator.classify_reply("Rohit dekh raha hai, thoda time chahiye, tabiyat theek nahi") == Intent.HARDSHIP


def test_formal_deadline_is_a_week_out():
    import copy
    p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), copy.deepcopy(m.PROMISES))
    d = next(x for x in p.decisions(m.TODAY) if x.debtor_id == "d2")
    assert (m.TODAY + timedelta(days=7)).strftime("%d %b") in d.draft


def test_tamil_debtor_gets_tamil_draft():
    import copy
    p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), copy.deepcopy(m.PROMISES))
    d = next(x for x in p.decisions(m.TODAY) if x.debtor_id == "d5")
    assert any("\u0b80" <= c <= "\u0bff" for c in d.draft)


def test_gym_owner_sends_formal_and_sharma_pays():
    r = gym.run()
    assert r.per_persona["d2"]["paid"] > 0
    assert r.guardian_violations == 0
