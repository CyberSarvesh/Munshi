"""Voice notes in, spoken brief out. Offline: SIE and Google are faked; files go to a temp folder."""
import base64
import hashlib
import json

import pytest

from munshi import sie, voice
from munshi.demo.session import DemoSession
from munshi.schemas import Intent

AUDIO = b"fake-webm-bytes"


@pytest.fixture
def vdir(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "VOICE_DIR", tmp_path)
    monkeypatch.setattr(voice, "TRANSCRIPTS", tmp_path / "transcripts.json")
    return tmp_path


def test_voice_note_goes_through_the_normal_pipeline(monkeypatch, vdir):
    seen = {}

    def fake(audio, fmt, language):
        seen.update(fmt=fmt, language=language)
        return "Bhai 10 tareekh ko pakka bhej dunga"
    monkeypatch.setattr(sie, "transcribe", fake)
    s = DemoSession()
    s.debtor_voice("d1", AUDIO, "webm")
    msg = s.debtor_chats["d1"][-1]
    assert msg["voice"]["engine"] == "sie" and msg["text"] == "Bhai 10 tareekh ko pakka bhej dunga"
    assert seen == {"fmt": "webm", "language": "hinglish"}            # the debtor's language is the hint
    assert any(t.startswith('voice -> sie: "Bhai 10') for t in s.trace)
    assert "promise kiya hai" in s.owner_chat[-1]["text"]


def test_unheard_voice_note_is_flagged_not_guessed(monkeypatch, vdir):
    monkeypatch.setattr(sie, "transcribe", lambda *a: "")
    monkeypatch.setattr(voice, "google_available", lambda: False)
    s = DemoSession()
    before = len(s.pipe.promises)
    s.debtor_voice("d1", AUDIO, "webm")
    assert "sun nahi paaya" in s.owner_chat[-1]["text"] and len(s.pipe.promises) == before


def test_saved_transcript_works_when_sie_is_down(monkeypatch, vdir):
    monkeypatch.setattr(sie, "transcribe", lambda *a: "")
    (vdir / "transcripts.json").write_text(json.dumps(
        {hashlib.sha1(AUDIO).hexdigest(): {"id": "x", "text": "Maal kam aaya tha"}}), encoding="utf-8")
    assert voice.transcribe(AUDIO, "mp3", "mr") == ("Maal kam aaya tha", "saved")


def test_google_stt_is_only_a_fallback(monkeypatch, vdir):
    monkeypatch.setattr(sie, "transcribe", lambda *a: "")
    monkeypatch.setattr(voice, "google_available", lambda: True)
    monkeypatch.setattr(voice, "_google", lambda url, body, timeout=15:
                        {"results": [{"alternatives": [{"transcript": "kal bhej dunga"}]}]})
    assert voice.transcribe(AUDIO, "webm", "hinglish") == ("kal bhej dunga", "google")
    monkeypatch.setattr(sie, "transcribe", lambda *a: "from sie")
    assert voice.transcribe(AUDIO, "webm", "hinglish") == ("from sie", "sie")


def test_speak_caches_on_disk(monkeypatch, vdir):
    calls = []
    monkeypatch.setattr(voice, "_google", lambda url, body, timeout=15:
                        calls.append(body) or {"audioContent": base64.b64encode(b"MP3").decode()})
    assert voice.speak("नमस्ते", "hi-IN") == b"MP3"
    assert voice.speak("नमस्ते", "hi-IN") == b"MP3" and len(calls) == 1   # second time from the cache


def test_no_google_no_cache_means_no_voice(monkeypatch, vdir):
    monkeypatch.setattr(voice, "_google", lambda *a, **k: None)
    monkeypatch.setattr(voice, "google_available", lambda: False)
    assert voice.speak("kuch bhi") is None and not voice.can_speak("kuch bhi")


def test_spoken_brief_is_short_hindi_with_indian_numbers():
    t = DemoSession().spoken_brief()
    assert t.startswith("नमस्ते Rajesh जी") and "3,67,000 रुपये" in t
    assert "Ramesh Kumar" in t and "एक या दो" in t and "*" not in t


def test_samples_only_listed_when_the_audio_exists(vdir):
    assert voice.available_samples() == []
    (vdir / "anil_dispute.mp3").write_bytes(b"x")
    got = voice.available_samples()
    assert [g["id"] for g in got] == ["anil_dispute"] and got[0]["debtor"] == "d3"


def test_sample_voice_note_reaches_the_dispute_flow(monkeypatch, vdir):
    (vdir / "anil_dispute.mp3").write_bytes(b"mp3")
    monkeypatch.setattr(sie, "transcribe", lambda *a: "Maal kam aaya tha, pehle woh dekho")
    s = DemoSession()
    smp, audio = voice.sample("anil_dispute")
    s.debtor_voice(smp["debtor"], audio, "mp3", "/samples/voice/anil_dispute.mp3")
    assert s.debtor_chats["d3"][-1]["voice"]["src"].endswith("anil_dispute.mp3")
    assert "Dispute" in s.owner_chat[-1]["text"]
    assert s.pipe.handle_reply("d3", "Maal kam aaya tha", s.day).intent == Intent.DISPUTE
