import copy

from munshi import mock_data as m
from munshi.agents import negotiator
from munshi.pipeline import Pipeline
from munshi.schemas import Decision, Tone


def _devanagari(s):
    return any("\u0900" <= c <= "\u097f" for c in s)


def test_anil_gets_marathi_templates():
    anil = next(d for d in m.DEBTORS if d.id == "d3")
    assert anil.language == "mr"
    ctx = {"biz": "Gupta Agencies", "amount": 60000.0, "invoices": "INV-303", "days_overdue": 40,
           "last_promise": None, "ask_date": "12 Dec"}
    for tone in (Tone.WARM, Tone.FIRM, Tone.PLAN):
        out = negotiator.draft(Decision("d3", tone, "r"), anil, ctx)
        assert _devanagari(out) and "₹60,000" in out and "INV-303" in out


def test_marathi_formal_notice_stays_english():
    anil = next(d for d in m.DEBTORS if d.id == "d3")
    ctx = {"biz": "G", "amount": 60000.0, "invoices": "INV-303", "days_overdue": 40,
           "last_promise": None, "ask_date": "12 Dec"}
    assert "MSMED" in negotiator.draft(Decision("d3", Tone.FORMAL, "r"), anil, ctx)


def test_every_language_table_covers_the_same_tones():
    for lang, table in negotiator.TEMPLATES_BY_LANGUAGE.items():
        assert set(table) == {Tone.WARM, Tone.FIRM, Tone.PLAN}, lang


def test_unknown_language_uses_default_templates():
    d = copy.deepcopy(m.DEBTORS[0])
    d.language = "xx"
    ctx = {"biz": "G", "amount": 1000.0, "invoices": "INV-1", "days_overdue": 3,
           "last_promise": None, "ask_date": "12 Dec"}
    assert "Namaste" in negotiator.draft(Decision("d1", Tone.WARM, "r"), d, ctx)
