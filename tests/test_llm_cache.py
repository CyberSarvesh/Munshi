"""llm.chat: cache is bounded, can be skipped, and a failure is never cached or raised. A fake `openai`, no network."""
import sys
import types

import pytest

from munshi import llm


class FakeOpenAI:
    calls = 0
    fail = False

    def __init__(self, **kw):
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self._create))

    def _create(self, **kw):
        FakeOpenAI.calls += 1
        if FakeOpenAI.fail:
            raise TimeoutError("slow")
        msg = types.SimpleNamespace(content=f"reply {FakeOpenAI.calls}")
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


@pytest.fixture(autouse=True)
def fake_openai(monkeypatch):
    FakeOpenAI.calls, FakeOpenAI.fail = 0, False
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "_external", lambda: True)          # these tests are about the outside endpoint
    llm._cache.clear()
    yield
    llm._cache.clear()


def test_same_question_is_answered_once():
    assert llm.chat("s", "u") == llm.chat("s", "u") == "reply 1" and FakeOpenAI.calls == 1


def test_cache_false_asks_again_and_stores_nothing():
    assert llm.chat("s", "u", cache=False) == "reply 1"
    assert llm.chat("s", "u", cache=False) == "reply 2"
    assert not llm._cache


def test_cache_is_bounded():
    for i in range(llm.CACHE_SIZE + 50):
        llm.chat("s", f"question {i}")
    assert len(llm._cache) == llm.CACHE_SIZE
    assert ("external", "s", "question 0", 0.4) not in llm._cache
    assert ("external", "s", f"question {llm.CACHE_SIZE + 49}", 0.4) in llm._cache


def test_a_failure_returns_none_and_is_not_remembered():
    FakeOpenAI.fail = True
    assert llm.chat("s", "u") is None and not llm._cache
    FakeOpenAI.fail = False
    assert llm.chat("s", "u") == "reply 2"


def test_without_a_key_it_never_imports_or_calls(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: False)
    assert llm.chat("s", "u") is None and FakeOpenAI.calls == 0
