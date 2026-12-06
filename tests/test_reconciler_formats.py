"""Real-world bank SMS shapes the demo's SMS simulator offers: the payer must not be the channel name."""
from datetime import date

import pytest

from munshi.agents.reconciler import parse_sms

D = date(2026, 12, 6)


@pytest.mark.parametrize("raw,payer", [
    ("Rs.10,000.00 credited to a/c XX4521 by NEFT-IYER STORES-CHN on 06-12-26", "IYER STORES"),
    ("Rs 10000 credited to your a/c XX4521 by UPI/LAKSHMI IYER on 06-12-26", "LAKSHMI IYER"),
    ("INR 30,000.00 credited to A/c XX4521 on 06-12-26 by IMPS from SHARMA TRADERS", "SHARMA TRADERS"),
    ("A/c XX4521 credited INR 5,000 UPI Ref 6612 from VPA laxmi.iyer@okaxis", "laxmi.iyer"),
    ("UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 10-12-2026", "RAMESH K"),
    ("NEFT CR SHARMA TRADERS Rs 15000 05-DEC-26", "SHARMA TRADERS"),
])
def test_payer_is_the_person_not_the_channel(raw, payer):
    p = parse_sms(raw, D)
    assert p is not None and p.payer_text == payer


def test_debit_is_ignored():
    assert parse_sms("Your a/c is debited Rs 2,500 for electricity bill", D) is None


# ---------------------------------------------------------------- matching (offline: no SIE)
import copy  # noqa: E402

from munshi import mock_data as m  # noqa: E402
from munshi.agents import reconciler  # noqa: E402
from munshi.pipeline import Pipeline  # noqa: E402

# The five messy SMS the demo's "Try a messy one" button cycles through (munshi/demo/static/index.html)
MESSY = [
    ("UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 10-12-2026", "d1"),
    ("A/c XX4521 credited INR 5,000 UPI Ref 6612 from VPA laxmi.iyer@okaxis", "d5"),
    ("Rs.10,000.00 credited to a/c XX4521 by NEFT-IYER STORES-CHN on 06-12-26", "d5"),
    ("INR 30,000.00 credited to A/c XX4521 on 06-12-26 by IMPS from SHARMA TRADERS", "d2"),
    ("Your a/c is debited Rs 2,500 for electricity bill", None),
]


def _pipe():
    return Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), [])


@pytest.mark.parametrize("raw,want", MESSY)
def test_messy_sms_land_on_the_right_debtor_offline(raw, want):
    p = _pipe()
    pay = p.ingest_sms(raw, D)
    if want is None:
        assert pay is None
        return
    assert pay.matched_debtor == want and pay.match_confidence >= 0.5, (pay.payer_text, pay.match_confidence)
    assert pay in p.payments and pay not in p.unmatched


@pytest.mark.parametrize("raw,clean", [
    ("laxmi.iyer@okaxis", "laxmi iyer"),
    ("ramesh_k99@ybl", "ramesh k"),
    ("IYER STORES", "IYER STORES"),
    ("sharma.traders", "sharma traders"),
])
def test_normalise_payer(raw, clean):
    assert reconciler.normalise_payer(raw) == clean


def test_laxmi_and_lakshmi_are_the_same_name():
    assert reconciler.name_similarity("laxmi iyer", "Lakshmi Iyer") > 0.9


def test_a_similar_but_different_name_is_not_guessed():
    # Ramesh Kumar is a customer; Rajesh Kumar is somebody else. The owner is asked, not told.
    p = _pipe()
    pay = p.ingest_sms("Rs 7000 credited by UPI/CR/1/RAJESH KUMAR/HDFC", D)
    assert pay.matched_debtor is None and pay in p.unmatched


def test_sharing_only_a_surname_is_not_a_match():
    assert reconciler.name_similarity("KUMAR", "Ramesh Kumar") == 0.0
    p = _pipe()
    pay = p.ingest_sms("Rs 7000 credited by UPI/CR/1/KUMAR/HDFC", D)
    assert pay.matched_debtor is None and pay in p.unmatched


def test_unknown_payer_still_goes_to_the_owner():
    p = _pipe()
    pay = p.ingest_sms("Rs 100 credited by ZZZ QQQ", D)
    assert pay.matched_debtor is None and pay in p.unmatched


def test_shop_name_alone_is_enough():
    p = _pipe()
    pay = p.ingest_sms("Rs 3000 credited by NEFT-PATIL AGRO-NSK on 06-12-26", D)
    assert pay.matched_debtor == "d3"
