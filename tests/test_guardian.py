import pytest

from munshi.agents import guardian
from munshi.schemas import Decision, Tone


@pytest.mark.parametrize("text,flag", [
    ("Paisa de do warna police bulaunga", "threat"),
    ("Sabko bata dunga bazaar mein", "shaming"),
    ("Tumhare bete ko bata dunga", "third_party"),
    ("Tum saala bewakoof ho", "abuse"),
    ("Court mein ghaseet lunga, warrant aayega", "fake_legal"),
])
def test_guardian_blocks_bad_text(text, flag):
    r = guardian.check(text, Tone.FIRM)
    assert not r.ok and flag in r.violations


def test_guardian_passes_polite_text():
    assert guardian.check("Sharma ji, 10 tareekh tak ho jayega?", Tone.WARM).ok


def test_formal_needs_owner():
    assert not guardian.check("Notice under MSMED Act", Tone.FORMAL).ok
    assert guardian.check("Notice under MSMED Act", Tone.FORMAL, owner_approved=True).ok


def test_no_contact_while_paused():
    assert "contact_while_paused" in guardian.check("Reminder", Tone.PAUSE).violations


def test_apply_blocks_decision():
    d = guardian.apply(Decision("d1", Tone.FIRM, "x", draft="police bulaunga", needs_owner_approval=False))
    assert d.blocked_by_guardian and d.needs_owner_approval
