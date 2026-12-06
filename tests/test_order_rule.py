"""R11: an order is goods plus a request, and it outranks a promise in the same message. Offline."""
import pytest

from munshi import eval_intents as ev
from munshi.agents import negotiator
from munshi.agents.negotiator import is_order
from munshi.schemas import Intent

ORDERS = [
    "agle hafte payment kar dunga, abhi 30 bag aur bhej do",         # promise + order: the Credit Gate must run
    "stock chahiye bhai, rate wahi rakhna jo pichli baar tha",
    "20 hazaar ka aur maal bhej do udhaar pe",
    "naya stock chahiye, 50 bag cheeni bhej do",
    "नया माल भेज दो, 30 बोरी चावल चाहिए",
    "50 गोणी गहू पाठवा, पैसे नंतर देतो",
    "புதிய சரக்கு வேண்டும், 40 மூட்டை அரிசி அனுப்புங்கள்",
    "Please send another 15 cartons on credit, will clear all dues next month",
]
NOT_ORDERS = [
    "Bhai 10 tareekh ko pakka bhej dunga",                              # a promise
    "abhi 10 hazaar bhej raha hoon, baaki baad mein",                   # a part payment
    "Bhej diya kal UPI se",                                             # a paid claim
    "bill bhej do, phir payment karta hu",                              # asking for a document
    "statement bhej do na, hisaab dekhna hai",
    "challan bhej do pehle, phir baat karte hain",
    "maal kam aaya tha, baaki maal bhej do pehle",                      # a complaint: the goods were short
    "maal kharab nikla, naya bhej do",
    "माल कम आया था, बाकी माल भेज दो पहले",
    "The goods were damaged, please send replacements first",
    "Market bahut slow hai, thoda wait karo",
    "screenshot bhej dun?",
    "bhai thoda aur time chahiye",                                      # asking for time, not goods
    "aur 2 din chahiye, phir bhej dunga",
    "udhaar chukane ke liye thoda waqt chahiye",
    "बाकी उधार अगले हफ्ते, थोडा वेळ पाहिजे",
    "need credit period extended by a week",
]


@pytest.mark.parametrize("text", ORDERS)
def test_orders_are_orders(text):
    assert is_order(text), text
    assert negotiator.classify_reply(text) == Intent.NEW_ORDER


@pytest.mark.parametrize("text", NOT_ORDERS)
def test_other_replies_are_not_orders(text):
    assert not is_order(text), text


def test_the_order_rule_never_fires_on_a_labelled_non_order():
    """On both labelled files: no false orders. (The rule's words came from the task brief, not from these files.)"""
    from pathlib import Path
    for path in (ev.DATA, Path(ev.DATA).with_name("replies_holdout.csv")):
        for text, gold, _ in ev.load(path):
            if gold != "new_order":
                assert not is_order(text), (gold, text)


def test_grief_still_wins_over_an_order():
    assert negotiator.classify_reply("papa hospital mein hain, stock chahiye bhej do") == Intent.HARDSHIP


def test_an_order_with_a_promise_reaches_the_credit_gate():
    import copy

    from munshi import mock_data as m
    from munshi.pipeline import Pipeline
    p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), copy.deepcopy(m.PROMISES))
    out = p.handle_reply("d5", "agle hafte payment kar dunga, abhi 30 hazaar ka maal aur bhej do", m.TODAY)
    assert out.intent == Intent.NEW_ORDER and out.gate is not None
