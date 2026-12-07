"""LLM drafts: used only when fact-checked and Guardian-clean. No network, no key."""
import copy

import pytest

from munshi import llm, mock_data as m
from munshi.agents import negotiator
from munshi.pipeline import Pipeline
from munshi.schemas import Decision, Tone

CTX = {"biz": "Gupta Agencies", "amount": 42000.0, "invoices": "INV-101", "days_overdue": 20,
       "last_promise": "10 tareekh ko pakka", "ask_date": "12 Dec"}
GOOD = "Namaste Ramesh ji 🙏 ₹42,000 ({inv}) pending hai. 12 Dec tak ho jayega?"


def debtor(i=0):
    return copy.deepcopy(m.DEBTORS[i])


def dec(tone=Tone.WARM):
    return Decision("d1", tone, "why", ["e"])


@pytest.fixture()
def llm_on(monkeypatch):
    monkeypatch.setattr(negotiator, "llm_enabled", lambda: True)

    def say(text):
        monkeypatch.setattr(llm, "chat", lambda *a, **k: text)
    return say


def template(tone=Tone.WARM, d=None):
    return negotiator._template(dec(tone), d or debtor(), CTX)


def test_good_llm_draft_is_used(llm_on):
    text = GOOD.format(inv="INV-101")
    llm_on(text)
    assert negotiator.draft(dec(), debtor(), CTX) == text


def test_wrong_amount_falls_back(llm_on):
    llm_on("Ramesh ji ₹45,000 (INV-101) pending hai.")
    assert negotiator.draft(dec(), debtor(), CTX) == template()


def test_extra_amount_falls_back(llm_on):
    llm_on("Ramesh ji ₹42,000 (INV-101) pending hai, aur ₹5,000 late fee.")
    assert negotiator.draft(dec(), debtor(), CTX) == template()


def test_missing_invoice_id_falls_back(llm_on):
    llm_on("Ramesh ji ₹42,000 pending hai.")
    assert negotiator.draft(dec(), debtor(), CTX) == template()


def test_threat_falls_back(llm_on):
    llm_on("Ramesh ji ₹42,000 (INV-101) do warna police bulaunga.")
    assert negotiator.draft(dec(), debtor(), CTX) == template()


def test_formal_never_uses_llm(llm_on, monkeypatch):
    called = []
    monkeypatch.setattr(llm, "chat", lambda *a, **k: called.append(1) or "x")
    monkeypatch.setattr(negotiator, "llm_enabled", lambda: True)
    out = negotiator.draft(dec(Tone.FORMAL), debtor(), CTX)
    assert not called and "MSMED" in out


def test_llm_returning_none_falls_back(llm_on):
    llm_on(None)
    assert negotiator.draft(dec(), debtor(), CTX) == template()


def test_plan_may_mention_half(llm_on):
    llm_on("Lakshmi ji ₹42,000 (INV-101): ₹21,000 is hafte, baaki ₹21,000 15 din mein?")
    assert "₹21,000" in negotiator.draft(dec(Tone.PLAN), debtor(4), CTX)


def test_year_and_invoice_digits_are_not_amounts():
    ok = "Ramesh ji ₹42,000 (INV-1001) pending hai, 12 Dec 2026 tak?"
    assert negotiator.check_draft(ok, Tone.WARM, {**CTX, "invoices": "INV-1001"}) is None


def test_llm_drafts_are_on_by_default_and_need_an_llm(monkeypatch):
    from types import SimpleNamespace
    assert negotiator.settings.llm_drafts is True or __import__("os").getenv("MUNSHI_LLM_DRAFTS")
    monkeypatch.setattr(negotiator, "settings", SimpleNamespace(llm_drafts=True))
    monkeypatch.setattr(llm, "available", lambda: False)
    assert negotiator.llm_enabled() is False                 # no SIE and no outside key: templates
    monkeypatch.setattr(negotiator, "settings", SimpleNamespace(llm_drafts=False))
    monkeypatch.setattr(llm, "available", lambda: True)
    assert negotiator.llm_enabled() is False                 # MUNSHI_LLM_DRAFTS=false: templates


def test_gym_forces_templates(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(negotiator, "settings", SimpleNamespace(llm_drafts=True))
    monkeypatch.setattr(llm, "available", lambda: True)
    assert negotiator.llm_enabled() is True
    with negotiator.templates_only():
        assert negotiator.llm_enabled() is False


def test_chat_never_raises_and_returns_none(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    llm._cache.clear()
    import builtins
    real = builtins.__import__

    def boom(name, *a, **k):
        if name == "openai":
            raise RuntimeError("down")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", boom)
    assert llm.chat("s", "u") is None


def test_pipeline_drafts_stay_templates_without_llm():
    p = Pipeline(copy.deepcopy(m.DEBTORS), copy.deepcopy(m.INVOICES), copy.deepcopy(m.PROMISES), "T")
    assert all(d.draft for d in p.decisions(m.TODAY) if d.tone in (Tone.WARM, Tone.FIRM, Tone.PLAN))


def test_drafts_go_to_sie_when_no_outside_llm_is_set(monkeypatch):
    from munshi import sie
    seen = {}

    def fake(messages, tools=None, model=None, **k):
        seen.update(model=model, system=messages[0]["content"])
        return {"content": "<think>hmm</think> Ramesh ji, ₹42,000 (INV-101) pending hai."}
    monkeypatch.setattr(llm, "_external", lambda: False)
    monkeypatch.setattr(sie, "mode", lambda: "live")
    monkeypatch.setattr(sie, "_sie", lambda: object())
    monkeypatch.setattr(sie, "chat", fake)
    llm._cache.clear()
    assert llm.backend() == "sie"
    assert llm.chat("sys", "user") == "Ramesh ji, ₹42,000 (INV-101) pending hai."
    assert seen["model"] == llm.settings.draft_model
    monkeypatch.setattr(sie, "chat", lambda *a, **k: None)
    llm._cache.clear()
    assert llm.chat("sys", "user") is None                   # SIE did not answer: the caller uses the template


def test_the_card_says_who_worded_the_draft(monkeypatch):
    from munshi.demo.session import DemoSession
    s = DemoSession()                                        # offline: template drafts
    s.owner_text("why 1")
    assert "\nDraft:\n" in s.owner_chat[-1]["text"]
    monkeypatch.setitem(negotiator.LLM_WRITTEN, s.items[0].draft, "sie")
    s.owner_text("why 1")
    assert "worded by Gemma on SIE" in s.owner_chat[-1]["text"]
