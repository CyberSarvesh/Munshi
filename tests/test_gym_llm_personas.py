"""LLM-played Gym personas: opt-in, the hidden truth unchanged, scripted words as the fallback. No network."""
import pytest

from munshi import gym, llm
from munshi.schemas import Intent


@pytest.fixture()
def fake_llm(monkeypatch):
    calls = []
    monkeypatch.setattr(llm, "available", lambda: True)

    def chat(system, user, temperature=0.4, cache=True):
        calls.append((system, user, temperature, cache))
        return "Arre bhai, thoda samay do, dekhta hoon"          # a reply no script contains
    monkeypatch.setattr(llm, "chat", chat)
    return calls


def test_default_is_scripted_and_never_calls_the_llm(monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *a, **k: pytest.fail("the LLM must not be called by default"))
    r = gym.run()
    assert r.persona_mode == "scripted" and r.llm_replies == 0 and r.replies > 0
    assert "personas:" not in r.summary()


def test_scripted_numbers_are_unchanged_by_this_feature():
    assert gym.run().summary() == gym.run().summary()
    assert gym.run().guardian_violations == 0


def test_unknown_persona_mode_is_refused():
    with pytest.raises(ValueError):
        gym.run(personas="chatgpt")


def test_llm_personas_word_the_replies_but_keep_the_hidden_truth(fake_llm):
    scripted, llmrun = gym.run(), gym.run(personas="llm")
    assert llmrun.persona_mode == "llm" and llmrun.llm_replies > 0 and llmrun.llm_replies <= llmrun.replies
    assert f"LLM wrote {llmrun.llm_replies} of {llmrun.replies}" in llmrun.summary()
    # who pays, and how much, is decided by the hidden truth, not by the LLM's words
    assert {k: v["paid"] for k, v in llmrun.per_persona.items()} == {k: v["paid"] for k, v in scripted.per_persona.items()}
    assert llmrun.guardian_violations == 0


def test_the_prompt_does_not_leak_the_hidden_script(fake_llm):
    gym.run(personas="llm")
    assert fake_llm
    for system, user, temp, cache in fake_llm:
        assert "Bhai 10 tareekh ko pakka" not in system + user          # no scripted lines handed over
        assert temp == 0.9
        assert cache is False                                           # fresh wording each time, not a replay


def test_the_reminder_bot_run_never_asks_the_llm(fake_llm):
    r = gym.run(policy="reminder_bot", personas="llm")
    assert not fake_llm and r.llm_replies == 0 and r.persona_mode == "scripted"


def test_ghost_never_replies_even_with_an_llm(fake_llm):
    p = gym.make_persona("d4", "llm")
    assert p.react(gym.Tone.WARM, 0, 1000.0, "Namaste").reply is None and not fake_llm


@pytest.mark.parametrize("answer", [None, "", "  ", "ok"])
def test_unusable_llm_answer_falls_back_to_the_scripted_words(monkeypatch, answer):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: answer)
    p = gym.make_persona("d3", "llm")
    r = p.react(gym.Tone.WARM, 0, 1000.0, "Namaste")
    assert r.reply == "Maal kam aaya tha, bill galat hai" and r.intent == Intent.DISPUTE and p.llm_replies == 0


def test_no_llm_key_runs_and_says_so():
    r = gym.run(personas="llm")                  # conftest has no LLM key
    assert r.persona_mode == "llm" and r.llm_replies == 0
    assert "LLM wrote 0 of" in r.summary()
    assert r.recovery_rate == gym.run().recovery_rate


def test_long_replies_are_cut(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: "x" * 1000)
    assert len(gym.make_persona("d3", "llm").react(gym.Tone.WARM, 0, 1.0, "m").reply) == 300
