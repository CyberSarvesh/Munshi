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
