from datetime import date

from munshi import mock_data as m
from munshi.agents import reader

KHATA = """
| Naam | Rakam |
Ramesh Kumar  ₹42,000 udhaar 12/10/26
Sharma ji 15000/- jama 05-11-2026
Anil Patil 8000 udhaar 3 Nov
Unknown Shop 500
Total 65500
"""

INVOICE = """
TAX INVOICE
Invoice No: GA/2026/0147
Date: 14/11/2026
GSTIN: 27ABCDE1234F1Z5
Bill To: Patil Agro, Nashik
Subtotal 55,000.00
GST 5% 2,750.00
Grand Total: 57,750.00
"""

CHAT = """12/11/26, 4:05 pm - Sharma: Bhai friday tak bhej dunga
12/11/26, 4:06 pm - Me: Pakka na?
13/11/26, 9:00 am - Sharma: Haan pakka
subah tak confirm karta hoon
"""


def test_khata_lines_parsed():
    es = reader.parse_khata(KHATA, m.DEBTORS)
    names = [e.name for e in es]
    assert "Ramesh Kumar" in names and not any("Total" in e.raw for e in es)
    r = next(e for e in es if e.name == "Ramesh Kumar")
    assert r.amount == 42000 and r.kind == "credit" and r.on == date(2026, 10, 12)
    assert r.debtor_id == "d1" and not r.needs_review


def test_khata_payment_direction():
    s = next(e for e in reader.parse_khata(KHATA, m.DEBTORS) if "Sharma" in e.name)
    assert s.kind == "payment" and s.amount == 15000 and s.debtor_id == "d2"


def test_khata_text_month_date():
    a = next(e for e in reader.parse_khata(KHATA, m.DEBTORS) if "Anil" in e.name)
    assert a.on == date(2026, 11, 3) and a.debtor_id == "d3"


def test_unknown_or_undated_needs_review():
    u = next(e for e in reader.parse_khata(KHATA, m.DEBTORS) if "Unknown" in e.name)
    assert u.needs_review and u.debtor_id is None


def test_entries_become_invoices_only_when_safe():
    inv = reader.entries_to_invoices(reader.parse_khata(KHATA, m.DEBTORS))
    assert {i.debtor_id for i in inv} == {"d1", "d3"}
    assert all(i.due_on > i.issued_on for i in inv)


def test_invoice_fields():
    r = reader.parse_invoice(INVOICE)
    assert r.invoice_no == "GA/2026/0147"
    assert r.gstin == "27ABCDE1234F1Z5" and r.gstin_valid
    assert r.issued_on == date(2026, 11, 14)
    assert r.total == 57750.0
    assert r.buyer.startswith("Patil Agro")
    assert not r.needs_review


def test_bad_gstin_flagged():
    r = reader.parse_invoice(INVOICE.replace("27ABCDE1234F1Z5", "99ABCDE1234F1Z5").replace("99", "55", 1))
    assert not r.gstin_valid and r.needs_review


def test_whatsapp_parsed_and_joined():
    msgs = reader.parse_whatsapp(CHAT)
    assert len(msgs) == 3 and "subah tak" in msgs[2].text


def test_chat_promises_only_from_debtor():
    ps = reader.promises_from_chat(reader.parse_whatsapp(CHAT), "d2")
    assert ps and all(p.debtor_id == "d2" for p in ps)
    assert all("Pakka na" not in p.source_text for p in ps)


def test_offline_image_read_is_empty_not_a_crash(tmp_path):
    f = tmp_path / "k.png"
    f.write_bytes(b"x")
    assert reader.read_image(f, "khata", m.DEBTORS).entries == []
