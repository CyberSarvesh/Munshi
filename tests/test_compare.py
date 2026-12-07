"""The demo's "SIE vs offline" panel. Offline: SIE is faked where a test needs it."""
import threading
from types import SimpleNamespace

from munshi import sie
from munshi.demo import compare

REAL_SIE = sie._sie          # taken at import, before conftest swaps it for "always offline"


def test_offline_only_when_sie_is_down():
    r = compare.compare("Maal kam aaya tha, pehle woh dekho")
    assert r["live"] is False and r["sie"] is None
    assert r["offline"]["intent"] and r["offline"]["how"] == "model"


def test_rules_are_labelled_as_rules():
    r = compare.compare("Ghar mein tabiyat theek nahi, hospital mein hai")
    assert r["offline"]["intent"] == "hardship" and r["offline"]["how"] == "safety rule"


def test_sample_carries_its_truth_and_one_sample_is_an_honest_miss():
    s = compare.SAMPLES[0]
    assert compare.compare(s["text"])["truth"] == s["truth"]
    assert sum(1 for x in compare.SAMPLES if x.get("miss")) == 1


def test_both_reads_when_live(monkeypatch):
    seen = []

    def fake_client():
        return None if getattr(sie._local, "off", False) else object()

    monkeypatch.setattr(sie, "_sie", fake_client)
    monkeypatch.setattr(sie, "classify", lambda text, labels: (seen.append(sie.is_live()) or "dispute", 0.9))
    monkeypatch.setattr(sie, "extract_entities", lambda text, labels: [])
    r = compare.compare("ye bill sahi nahi hai")
    assert r["live"] and r["sie"]["intent"] == "dispute" and r["offline"]["intent"] == "dispute"
    assert seen == [True, False]                     # first with SIE, then with the local stand-ins


def test_local_only_is_per_thread(monkeypatch):
    monkeypatch.setattr(sie, "_sie", REAL_SIE)
    monkeypatch.setattr(sie, "_client", object())          # a "connected" client; nothing is ever called on it
    monkeypatch.setattr(sie, "_down", False)
    monkeypatch.setattr(sie, "settings", SimpleNamespace(offline=False))
    other = []
    with sie.local_only():
        assert sie._sie() is None and sie.mode() == "offline"
        t = threading.Thread(target=lambda: other.append(sie._sie() is not None))
        t.start(); t.join()
    assert other == [True]                           # another visitor's thread kept SIE
    assert sie._sie() is not None
