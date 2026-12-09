"""Gemma on SIE reads replies first; the rules still win before it, and the reranker is its fallback."""
from munshi.agents import negotiator
from munshi.schemas import Intent


def fake_chat(answer, seen=None):
    def chat(messages, **k):
        if seen is not None:
            seen.append(messages[-1]["content"])
        return None if answer is None else {"content": answer}
    return chat


def test_gemma_pick_is_used(monkeypatch):
    negotiator._intent_cache.clear()
    monkeypatch.setattr(negotiator.sie, "chat", fake_chat("dispute"))
    monkeypatch.setattr(negotiator.sie, "classify", lambda t, l: (_ for _ in ()).throw(AssertionError("reranker ran")))
    assert negotiator.read_reply("INV-202 ka rate galat lagaya hai") == (Intent.DISPUTE, 1.0, "gemma")


def test_reranker_takes_over_when_gemma_fails_or_wanders(monkeypatch):
    for answer in (None, "I think they will pay soon", ""):
        negotiator._intent_cache.clear()
        monkeypatch.setattr(negotiator.sie, "chat", fake_chat(answer))
        monkeypatch.setattr(negotiator.sie, "classify", lambda t, l: ("excuse", 0.4))
        assert negotiator.read_reply("dekhte hain") == (Intent.EXCUSE, 0.4, "reranker")


def test_a_promise_never_offers_gemma_paid_claim(monkeypatch):
    negotiator._intent_cache.clear()
    seen = []
    monkeypatch.setattr(negotiator.sie, "chat", fake_chat("promise_to_pay", seen))
    negotiator.read_reply("kal tak bhej dunga")
    assert "paid_claim" not in seen[0].split("Reply:")[0]


def test_rules_still_win_before_gemma(monkeypatch):
    monkeypatch.setattr(negotiator.sie, "chat", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Gemma ran")))
    assert negotiator.read_reply("papa hospital mein hain")[0] == Intent.HARDSHIP
    assert negotiator.read_reply("30 bag aur bhej do")[0] == Intent.NEW_ORDER


def test_switched_off_means_reranker_only(monkeypatch):
    negotiator._intent_cache.clear()
    monkeypatch.setattr(negotiator, "settings", type("S", (), {"llm_intent": False})())
    monkeypatch.setattr(negotiator.sie, "chat", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Gemma ran")))
    monkeypatch.setattr(negotiator.sie, "classify", lambda t, l: ("excuse", 0.4))
    assert negotiator.read_reply("dekhte hain")[2] == "reranker"
