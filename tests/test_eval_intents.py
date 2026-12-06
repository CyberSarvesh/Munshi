"""The labelled reply set loads and is well formed. These tests never call SIE."""
from collections import Counter

from munshi import eval_intents as ev
from munshi.schemas import Intent


def test_file_loads_and_is_big_enough():
    rows = ev.load()
    assert 80 <= len(rows) <= 130


def test_every_intent_is_covered_and_no_unknown_labels():
    c = Counter(r[1] for r in ev.load())
    assert set(c) == set(ev.INTENTS) == {i.value for i in Intent if i is not Intent.OTHER}
    assert all(n >= 10 for n in c.values()), c


def test_all_languages_present_and_no_duplicates_or_blanks():
    rows = ev.load()
    assert {r[2] for r in rows} >= {"hinglish", "hi", "mr", "ta", "en"}
    texts = [r[0] for r in rows]
    assert all(texts) and len(texts) == len(set(texts))


def test_scripts_match_their_language_tag():
    for text, _, lang in ev.load():
        has = lambda lo, hi: any(lo <= ch <= hi for ch in text)          # noqa: E731
        if lang in ("hi", "mr"):
            assert has("\u0900", "\u097f"), text
        if lang == "ta":
            assert has("\u0b80", "\u0bff"), text
        if lang in ("hinglish", "en"):
            assert not has("\u0900", "\u097f") and not has("\u0b80", "\u0bff"), text


HOLDOUT = ev.DATA.with_name("replies_holdout.csv")


def test_holdout_is_a_separate_balanced_set_with_no_overlap():
    ho, dev = ev.load(HOLDOUT), ev.load()
    assert 40 <= len(ho) <= 60
    assert {r[1] for r in ho} == set(ev.INTENTS) and all(n >= 6 for n in Counter(r[1] for r in ho).values())
    assert {r[2] for r in ho} >= {"hinglish", "hi", "mr", "ta", "en"}
    assert not {r[0] for r in ho} & {r[0] for r in dev}                 # nothing is in both files
    assert len({r[0] for r in ho}) == len(ho)


def test_holdout_runs_offline_through_the_same_code():
    r = ev.evaluate(ev.load(HOLDOUT))
    assert r["rows"] == len(ev.load(HOLDOUT)) and r["sie"] is None and 0 <= r["offline"]["accuracy"] <= 1


def test_the_confusion_table_shows_an_other_column():
    m = ev.metrics(["dispute", "excuse"], ["other", "excuse"])
    assert m["confusion"]["dispute"] == {"other": 1}
    assert "other" in ev._table("t", m).splitlines()[-8]       # the header row of the matrix
    assert m["accuracy"] == 0.5


def test_metrics_on_a_tiny_example():
    gold = ["dispute", "dispute", "excuse", "hardship"]
    pred = ["dispute", "excuse", "excuse", "hardship"]
    m = ev.metrics(gold, pred)
    assert m["accuracy"] == 0.75
    assert m["per_intent"]["dispute"]["precision"] == 1.0 and m["per_intent"]["dispute"]["recall"] == 0.5
    assert m["per_intent"]["excuse"]["precision"] == 0.5 and m["per_intent"]["excuse"]["recall"] == 1.0
    assert m["confusion"]["dispute"] == {"dispute": 1, "excuse": 1}


def test_offline_run_is_deterministic_and_never_uses_sie():
    rows = ev.load()
    a = ev.evaluate(rows)
    b = ev.evaluate(rows)
    assert a["offline"]["pred"] == b["offline"]["pred"]
    assert a["sie"] is None and a["sie_note"]            # conftest turns SIE off
    assert 0.0 <= a["offline"]["accuracy"] <= 1.0


def test_hardship_safety_rule_catches_clear_grief_words():
    from munshi.agents import negotiator
    for t in ("ghar mein shok hai, abhi paise ki baat mat karo", "papa hospital mein hain, abhi bahut mushkil hai"):
        assert negotiator.classify_reply(t) == Intent.HARDSHIP
