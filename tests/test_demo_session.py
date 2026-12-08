import pytest

from munshi.demo.session import DemoSession


@pytest.fixture()
def s():
    return DemoSession()


def last(s):
    return s.owner_chat[-1]["text"]


def test_brief_posted_first(s):
    assert "Aaj ka Hisaab" in s.owner_chat[0]["text"]
    assert "1. Ramesh Kumar" in s.owner_chat[0]["text"]


def test_why_then_send(s):
    s.owner_text("why 1")
    assert "Ramesh Kumar -- warm" in last(s) and "Reply **1** to send" in last(s)
    s.owner_text("1")
    assert "Sent to Ramesh Kumar" in last(s)
    assert s.debtor_chats["d1"][-1]["who"] == "business"


def test_promise_reply_notifies_owner(s):
    s.debtor_text("d1", "Bhai 10 tareekh ko pakka bhej dunga")
    assert "10 Dec" in last(s) and "promise" in last(s)


def test_bank_sms_closes_invoice_and_blocks_reminder(s):
    s.sms("UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 10-12-2026")
    assert "Paisa aaya" in last(s) and "Ramesh Kumar" in last(s)
    s.owner_text("1")
    assert "already paisa de diya" in last(s)
    assert not any(c["who"] == "business" for c in s.debtor_chats["d1"])


def test_unknown_sms_payer_is_not_guessed(s):
    s.sms("Rs 777 credited by ZZZ QQQ")
    assert "match nahi hua" in last(s)


def test_dispute_flow_with_options(s):
    s.debtor_text("d3", "Maal kam aaya tha, pehle woh dekho")
    assert "Dispute" in last(s) and "**A**" in last(s)
    s.owner_text("A")
    assert s.debtor_chats["d3"][-1]["who"] == "business"


def test_guardian_blocks_threat_then_offers_safe_version(s):
    s.owner_text('2 -- likh do "paisa do warna police mein complaint karenge"')
    assert "dhamki" in last(s)
    s.owner_text("haan")
    assert "respectful" in last(s)
    s.owner_text("1")
    sent = s.debtor_chats["d5"][-1]["text"]
    assert "police" not in sent.lower()


def test_meena_gets_silence_and_call_suggestion(s):
    s.owner_text("why meena")
    assert "koi message nahi" in last(s) and "personal call" in last(s)
    assert s.debtor_chats["d6"] == []


def test_credit_gate_allow_and_confirm(s):
    s.debtor_text("d5", "20 hazaar ka aur maal bhej do udhaar pe")
    assert "Credit Gate" in last(s) and "Allow" in last(s)
    s.owner_text("OK")
    assert "Order confirm" in last(s)


def test_credit_gate_hold_for_sharma(s):
    s.debtor_text("d2", "50 hazaar ka naya maal bhej do udhaar pe")
    assert "HOLD" in last(s)


def test_formal_needs_approve(s):
    s.owner_text("sharma")
    assert "Owner approval required" in last(s)
    assert s.debtor_chats["d2"] == []
    s.owner_text("APPROVE")
    assert "Formal notice" in last(s)
    assert "MSMED" in s.debtor_chats["d2"][-1]["text"]


def test_hardship_reply_pauses(s):
    s.debtor_text("d6", "Rohit dekh raha hai, thoda time chahiye, tabiyat theek nahi")
    assert "personal call" in last(s)


def test_unknown_text_gets_help(s):
    s.owner_text("blah blah")
    assert "samajh nahi" in last(s)


def test_reset_clears(s):
    s.owner_text("why 1")
    s.reset()
    assert len(s.owner_chat) == 1


def test_vikram_escalates_even_with_hardship_memory(s):
    from munshi.schemas import Tone
    assert s.decs["d4"].tone == Tone.ESCALATE


def test_evidence_has_no_duplicates(s):
    for d in s.decs.values():
        assert len(d.evidence) == len(set(d.evidence))


def test_indian_number_grouping(s):
    assert "Rs 3,67,000" in s.owner_chat[0]["text"]


def test_after_a_full_payment_the_card_says_settled_not_warm():
    s = DemoSession()
    s.sms("UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 05-12-2026")
    s.owner_text("why ramesh")
    card = s.owner_chat[-1]["text"]
    assert "settled" in card and "Reply **1**" not in card and "42,000" not in card
    s.owner_text("1")                                      # the brief's old number 1 still cannot chase him
    assert not any(m["who"] != "debtor" for m in s.debtor_chats["d1"])


def test_more_than_owed_is_flagged_for_the_owner():
    s = DemoSession()
    s.sms("UPI/CR/412345/RAMESH K/HDFC Rs 122000.00 credited on 05-12-2026")
    said = s.owner_chat[-1]["text"]
    assert "80,000 zyada" in said and "42,000" in said and s.status["d1"] == "settled"


def test_a_part_payment_re_plans_with_the_new_balance():
    s = DemoSession()
    s.sms("UPI/CR/412345/RAMESH K/HDFC Rs 20000.00 credited on 05-12-2026")
    assert "zyada" not in s.owner_chat[-1]["text"] and "22,000" in s.owner_chat[-1]["text"]
    s.owner_text("why ramesh")
    assert "22,000" in s.owner_chat[-1]["text"] and "Outstanding Rs 42,000" not in s.owner_chat[-1]["text"]
