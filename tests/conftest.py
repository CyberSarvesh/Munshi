import pytest

from munshi import sie


@pytest.fixture(autouse=True)
def offline_sie(monkeypatch):
    """Unit tests never call the real SIE server: fast, free and deterministic."""
    monkeypatch.setattr(sie, "_sie", lambda: None)


@pytest.fixture(autouse=True)
def fresh_agent_limit():
    """The per-minute agent limit is shared by every visitor of one server; each test is its own minute."""
    from munshi.demo import owner_agent
    owner_agent._recent.clear()
    yield
    owner_agent._recent.clear()
