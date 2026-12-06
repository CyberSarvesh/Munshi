"""Reader khata scene and the live event stream used by the demo."""
from munshi import events, sie
from munshi.demo.session import DemoSession


def test_khata_scene_matches_books_and_asks_about_unknown_name():
    s = DemoSession()
    s.khata_photo()
    assert s.owner_chat[-1]["image"].endswith("khata_page.png")
    s.khata_read()                                   # offline in tests: reads the page's typed transcript
    card = s.owner_chat[-1]["text"]
    assert card.startswith("📖 **Khata padh liya** -- 8 lines (typed transcript")
    assert "✓ Ramesh Kumar · ₹42,000 udhaar · 16 Oct -> INV-101" in card
    assert "✓ Lakshmi Iyer · ₹20,000 jama · 25 Nov -> recorded on INV-505" in card
    assert "❓ Pappu bhai" in card and "guess nahi" in card
    assert "**7 of 8**" in card
    assert s.state()["total_owed"] == 367000      # reading the khata never changes the ledger by itself


def test_trace_and_sie_calls_are_streamed():
    q = events.subscribe()
    try:
        s = DemoSession()
        s.debtor_text("d1", "Bhai 10 tareekh ko pakka bhej dunga")
        got = []
        while not q.empty():
            got.append(q.get_nowait())
    finally:
        events.unsubscribe(q)
    traces = [e for e in got if e["kind"] == "trace"]
    assert any(e["line"].startswith("intent -> promise_to_pay") for e in traces)
    assert [e["n"] for e in traces] == sorted(e["n"] for e in traces)
    assert any(e["kind"] == "sie" and e["op"] == "classify" for e in got)


def test_muted_thread_emits_nothing():
    q = events.subscribe()
    try:
        with events.muted():
            sie.embed(["hello"])
        assert q.empty()
    finally:
        events.unsubscribe(q)
