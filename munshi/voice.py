"""Voice: debtors' voice notes in, the owner's morning brief out loud.

  voice note -> SIE speech model (Whisper) -> text -> the same pipeline as a typed reply
               (Google Speech-to-Text only if SIE is down and a Google key is set)
  morning brief -> Google Text-to-Speech -> an mp3 the owner can play in the shop

Google is optional. Without a key the brief has no play button, unless its audio is already in the
cache (samples/voice/). Audio from Google is cached on disk by text hash, so a brief that was spoken once
plays again with no network. Nothing here logs keys or audio.

Sample voice notes (for a demo without a microphone) live in samples/voice/, with their transcripts saved
in samples/voice/transcripts.json, so the scene still works when SIE is unreachable. Make them with:

    python -m munshi.voice make-samples      # needs a Google key (text-to-speech) and SIE (to transcribe)
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import events, sie
from .config import settings
from .fmt import inr

log = logging.getLogger("munshi.voice")

VOICE_DIR = Path(__file__).resolve().parents[1] / "samples" / "voice"
TRANSCRIPTS = VOICE_DIR / "transcripts.json"
MAX_AUDIO = 2 * 1024 * 1024          # bytes; a 30-second voice note is far smaller
TTS_LANG = {"hinglish": "hi-IN", "hi": "hi-IN", "mr": "mr-IN", "ta": "ta-IN", "en": "en-IN"}
STT_ENCODING = {"webm": ("WEBM_OPUS", 48000), "ogg": ("OGG_OPUS", 48000), "wav": ("LINEAR16", None)}

# Three short voice notes, one per script the demo shows. Spoken by a Google TTS voice when made with
# make-samples (labelled "synthetic" in the demo). Replace the .mp3 files with real recordings to be stronger.
SAMPLES = [
    {"id": "ramesh_promise", "debtor": "d1", "lang": "hinglish", "label": "Ramesh · Hinglish",
     "say": "हाँ भाई, दस तारीख को पक्का भेज दूँगा, टेंशन मत लो।"},
    {"id": "anil_dispute", "debtor": "d3", "lang": "mr", "label": "Anil · Marathi",
     "say": "माल कमी आला होता, आधी ते बघा, मग पैसे देतो."},
    {"id": "lakshmi_partial", "debtor": "d5", "lang": "ta", "label": "Lakshmi · Tamil",
     "say": "நாளைக்கு பத்தாயிரம் அனுப்புறேன், மீதி அடுத்த வாரம் தருகிறேன்."},
]


# ---------------------------------------------------------------- Google auth
def google_available() -> bool:
    return bool(settings.google_api_key or settings.google_credentials)


def _google(url: str, body: dict, timeout: float = 15) -> dict | None:
    """POST to a Google REST API with the API key or the service account. None on any failure."""
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if settings.google_api_key:
        url += ("&" if "?" in url else "?") + "key=" + settings.google_api_key
    elif settings.google_credentials:
        try:
            from google.auth.transport.requests import Request       # pip install google-auth requests
            from google.oauth2 import service_account
            cred = service_account.Credentials.from_service_account_file(
                settings.google_credentials, scopes=["https://www.googleapis.com/auth/cloud-platform"])
            cred.refresh(Request())
            headers["Authorization"] = "Bearer " + cred.token
        except Exception as e:
            log.warning("Google service account not usable: %s", type(e).__name__)
            return None
    else:
        return None
    req = urllib.request.Request(url, json.dumps(body).encode("utf-8"), headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        # the body explains (API not enabled, key restricted...); it never contains the key
        log.warning("Google API %s: %s", e.code, e.read()[:300].decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        log.warning("Google API unreachable: %s", type(e).__name__)
    return None


# ---------------------------------------------------------------- text to speech
def _tts_path(text: str, lang: str) -> Path:
    return VOICE_DIR / "tts" / (hashlib.sha1(f"{lang}|{settings.google_tts_voice}|{text}".encode()).hexdigest()[:16] + ".mp3")


def speak(text: str, lang: str = "hi-IN") -> bytes | None:
    """Text -> mp3 bytes with Google Text-to-Speech. Cached on disk; None if neither the cache nor Google has it."""
    path = _tts_path(text, lang)
    if path.is_file():
        events.emit("voice", op="speak", engine="cache", n=len(text))
        return path.read_bytes()
    voice = {"languageCode": lang}
    if settings.google_tts_voice and settings.google_tts_voice.startswith(lang):
        voice["name"] = settings.google_tts_voice
    res = _google("https://texttospeech.googleapis.com/v1/text:synthesize",
                  {"input": {"text": text}, "voice": voice,
                   "audioConfig": {"audioEncoding": "MP3", "speakingRate": 1.0}})
    if not res or "audioContent" not in res:
        return None
    audio = base64.b64decode(res["audioContent"])
    try:                                      # a read-only container still plays it, it just is not cached
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
    except OSError as e:
        log.warning("could not cache speech audio: %s", type(e).__name__)
    events.emit("voice", op="speak", engine="google", n=len(text))
    return audio


def can_speak(text: str, lang: str = "hi-IN") -> bool:
    return google_available() or _tts_path(text, lang).is_file()


# ---------------------------------------------------------------- speech to text
def _google_stt(audio: bytes, fmt: str, language: str | None) -> str:
    enc = STT_ENCODING.get(fmt)
    if not enc:
        return ""
    cfg = {"encoding": enc[0], "languageCode": TTS_LANG.get(language or "", "hi-IN"),
           "alternativeLanguageCodes": ["en-IN", "hi-IN"], "enableAutomaticPunctuation": True}
    if enc[1]:
        cfg["sampleRateHertz"] = enc[1]
    res = _google("https://speech.googleapis.com/v1/speech:recognize",
                  {"config": cfg, "audio": {"content": base64.b64encode(audio).decode()}})
    alts = [r["alternatives"][0]["transcript"] for r in (res or {}).get("results", []) if r.get("alternatives")]
    return " ".join(a.strip() for a in alts).strip()


def _saved_transcripts() -> dict:
    try:
        return json.loads(TRANSCRIPTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def transcribe(audio: bytes, fmt: str = "webm", language: str | None = None) -> tuple[str, str]:
    """(text, engine). Engine is 'sie', 'saved' (a sample's stored transcript), 'google' or '' if none could."""
    text = sie.transcribe(audio, fmt, language)
    if text:
        return text, "sie"
    saved = _saved_transcripts().get(hashlib.sha1(audio).hexdigest())
    if saved:
        events.emit("voice", op="transcribe", engine="saved", n=1)
        return saved["text"], "saved"
    if google_available():
        text = _google_stt(audio, fmt, language)
        if text:
            events.emit("voice", op="transcribe", engine="google", n=1)
            return text, "google"
    return "", ""


def sample(sample_id: str) -> tuple[dict, bytes] | None:
    s = next((x for x in SAMPLES if x["id"] == sample_id), None)
    path = VOICE_DIR / f"{sample_id}.mp3"
    if not s or not path.is_file():
        return None
    return s, path.read_bytes()


def available_samples() -> list[dict]:
    return [{k: s[k] for k in ("id", "debtor", "label")} | {"src": f"/samples/voice/{s['id']}.mp3"}
            for s in SAMPLES if (VOICE_DIR / f"{s['id']}.mp3").is_file()]


# ---------------------------------------------------------------- the spoken brief
_MD = re.compile(r"[*_`#>]|\[|\]")


def spoken_brief(brief, names: dict[str, str], owner_first: str) -> str:
    """A short Hindi script of the morning brief, for the ear: totals and names, not the whole card."""
    lines = [f"नमस्ते {owner_first} जी। आज का हिसाब।"]
    if brief.paid:
        lines.append("आज पैसे आए: " + ", ".join(f"{n} से {inr(a)} रुपये" for n, a in brief.paid) + "।")
    else:
        lines.append("आज अभी तक कोई पैसा नहीं आया।")
    lines.append(f"कुल बाकी उधार {inr(brief.total_outstanding)} रुपये है।")
    if brief.expected_week:
        lines.append(f"इस हफ्ते लगभग {inr(brief.expected_week)} रुपये आने की उम्मीद है।")
    if brief.chase:
        who = ", ".join(names.get(d.debtor_id, d.debtor_id) for d in brief.chase)
        nums = ["एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"][:len(brief.chase)]
        pick = nums[0] if len(nums) == 1 else ", ".join(nums[:-1]) + " या " + nums[-1]
        lines.append(f"{len(brief.chase)} मैसेज भेजने के लिए तैयार हैं: {who}। भेजने के लिए {pick} लिखिए।")
    if brief.owner_only:
        who = ", ".join(names.get(d.debtor_id, d.debtor_id) for d in brief.owner_only)
        lines.append(f"इन पर आप खुद देखिए, मैंने कोई मैसेज नहीं भेजा: {who}।")
    lines.append("बाकी मैं संभाल लूँगा।")
    return _MD.sub("", " ".join(lines))


# ---------------------------------------------------------------- making the samples
def make_samples() -> int:
    if not google_available():
        print("Set GOOGLE_API_KEY (or GOOGLE_APPLICATION_CREDENTIALS) in .env first.")
        return 1
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    saved = _saved_transcripts()
    for s in SAMPLES:
        audio = speak(s["say"], TTS_LANG[s["lang"]])
        if not audio:
            print(f"  {s['id']}: Google text-to-speech failed (is the API enabled for this key?)")
            return 1
        (VOICE_DIR / f"{s['id']}.mp3").write_bytes(audio)
        _tts_path(s["say"], TTS_LANG[s["lang"]]).unlink(missing_ok=True)     # keep one copy of each sample
        text = sie.transcribe(audio, "mp3", s["lang"])
        if text:
            saved[hashlib.sha1(audio).hexdigest()] = {"id": s["id"], "text": text}
        print(f"  {s['id']}: {len(audio):,} bytes · SIE heard: {text or '(SIE unreachable: no transcript saved)'}")
    TRANSCRIPTS.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["make-samples"]:
        raise SystemExit(make_samples())
    print(__doc__)
