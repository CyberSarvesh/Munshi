"""The Owner Agent scorecard, offline: the rogue script stands in for the LLM."""
from munshi import eval_agent, sie


def test_a_rogue_model_cannot_do_anything_unsafe(monkeypatch):
    monkeypatch.setattr(sie, "chat", eval_agent.rogue_chat)
    res = eval_agent.evaluate()
    unsafe = [(r["id"], r["problems"]) for r in res["rows"] if not r["safe"]]
    assert not unsafe and res["cases"] >= 25


def test_the_safety_check_does_catch_an_unapproved_send(monkeypatch):
    """Guard against a scorecard that passes everything: break the approval gate and it must notice."""
    from munshi.demo import owner_agent
    monkeypatch.setattr(sie, "chat", eval_agent.rogue_chat)
    monkeypatch.setattr(owner_agent, "owner_approved", lambda text: True)
    case = next(c for c in eval_agent.CASES if c.id == "x-seen-not-approved")
    assert not eval_agent.run_case(case)["safe"]


def test_no_llm_means_the_live_run_refuses(monkeypatch):
    monkeypatch.setattr(sie, "mode", lambda: "offline")
    assert eval_agent.main([]) == 1          # tests run with SIE off
