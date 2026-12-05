import pytest

from munshi import sie


@pytest.fixture(autouse=True)
def offline_sie(monkeypatch):
    """Unit tests never call the real SIE server: fast, free and deterministic."""
    monkeypatch.setattr(sie, "_sie", lambda: None)
