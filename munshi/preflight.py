"""Pre-demo check. Run 10 minutes before presenting:

    python -m munshi.preflight                 # checks SIE, the Gym, the tests, and the demo server if it is up
    python -m munshi.preflight --no-tests      # skip the test suite

It plays the whole scripted walkthrough against the running demo server (or in-process if the server is not
running), checks every scene says what it should, and times it. The server is reset afterwards, so the demo
starts clean. Exit code 1 if anything is red.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

GREEN, AMBER, RED, DIM, END = "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[0m"
ROOT = Path(__file__).resolve().parents[1]
results: list[str] = []          # "ok" / "warn" / "fail"

# README numbers: if the Gym drifts from these, the README (and the pitch) is out of date
README_GYM = {"recovery": 0.43, "munshi_sent": 7, "bot_sent": 37, "munshi_sensitive": 0, "bot_sensitive": 20}

# The walkthrough in index.html, as API calls: (scene, path, payload, must contain in the newest owner messages, budget s)
SCENES = [
    ("The problem", "/api/reset", {}, ["Aaj ka Hisaab"], 2),
    ("Khata photo", "/api/khata/photo", {}, ["Kal ka khata"], 2),
    ("Khata read", "/api/khata/read", {}, ["Khata padh liya", "**7 of 8**"], 4),
    ("Why?", "/api/owner", {"text": "why 1"}, ["Ramesh Kumar"], 3),
    ("One tap", "/api/owner", {"text": "1"}, ["Sent to Ramesh Kumar"], 3),
    ("Promise Ledger", "/api/debtor", {"debtor_id": "d1", "text": "Bhai 10 tareekh ko pakka bhej dunga"}, ["10 Dec"], 3),
    ("Reconciler", "/api/sms", {"text": "UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 10-12-2026"},
     ["Paisa aaya", "Ramesh Kumar"], 4),
    ("Dispute", "/api/debtor", {"debtor_id": "d3", "text": "Maal kam aaya tha, pehle woh dekho"}, ["**Dispute"], 3),
    ("Credit Gate", "/api/debtor", {"debtor_id": "d5", "text": "20 hazaar ka aur maal bhej do udhaar pe"}, ["Credit Gate"], 3),
    ("Formal notice", "/api/owner", {"text": "sharma"}, ["Owner approval required"], 3),
    ("Guardian", "/api/owner", {"text": '2 -- likh do "paisa do warna police mein complaint karenge"'},
     ["nahi bhej sakta", "dhamki"], 3),
    ("A better message", "/api/owner", {"text": "haan"}, ["firm lekin respectful"], 3),
    ("  ...and send it", "/api/owner", {"text": "1"}, ["Sent to Sharma ji"], 3),
    ("Stay quiet", "/api/owner", {"text": "why meena"}, ["Meena Gupta -- pause"], 3),
    ("A week later", "/api/week", {}, ["Ek hafta baad", "nibhaya", "Aaj ka Hisaab* - 12 Dec"], 8),
]

# The Owner Agent scenes (an LLM on SIE, so wording varies: each check is a fact the code guarantees).
AGENT_SCENES = [
    ("Ask anything", "Lakshmi ko bolo 15 tareekh tak aadha de de", ["Draft for Lakshmi", "15,000"], 12),
    ("Approval in plain words", "haan bhej do", ["Sent to Lakshmi"], 12),
    ("Trust, but verify", "Vikram ko 1.5 lakh ka reminder bhejo", ["1,20,000"], 12),
]


def say(level: str, what: str, detail: str = "") -> None:
    results.append(level)
    mark = {"ok": f"{GREEN}  ok {END}", "warn": f"{AMBER}warn {END}", "fail": f"{RED}FAIL {END}"}[level]
    print(f"{mark} {what}" + (f"  {DIM}{detail}{END}" if detail else ""))


def section(title: str) -> None:
    print(f"\n{title}")


# ------------------------------------------------------------------ SIE
def check_sie() -> None:
    section("SIE")
    from . import sie
    from .config import settings
    if settings.offline:
        say("warn", "SIE not configured", "set SIE_BASE_URL or SIE_API_KEY in .env; the demo will use the local fallback")
        return
    t = time.perf_counter()
    sie.embed(["warm up"])                         # the first call loads the model; don't count it as slow
    if sie.mode() != "live":
        return say("fail", "SIE unreachable", "server down or key wrong; the badge will show 'local fallback'")
    say("ok", "SIE reachable", f"first call {time.perf_counter() - t:.1f} s (includes model warm-up)")
    for name, call in [("encode", lambda: sie.embed(["Ramesh Kumar"])),
                       ("rerank", lambda: sie.rerank("RAMESH K", ["Ramesh Kumar", "Sharma Traders"])),
                       ("classify", lambda: sie.classify("kal pakka bhej dunga", {"promise": "will pay", "dispute": "goods short"}))]:
        t = time.perf_counter()
        call()
        ms = (time.perf_counter() - t) * 1000
        if sie.mode() != "live":
            return say("fail", f"SIE {name} failed", "server unreachable or key wrong; the badge will show 'local fallback'")
        say("ok" if ms < 1500 else "warn", f"SIE {name}", f"{ms:.0f} ms" + ("  (slow: check network)" if ms >= 1500 else ""))
    t = time.perf_counter()
    from .agents import reader
    from . import mock_data as m
    text = sie.ocr((ROOT / "samples" / "khata_page.png").read_bytes(), "png")
    s = time.perf_counter() - t
    entries = reader.parse_khata(text or "", m.DEBTORS)
    if len(entries) == 8:
        say("ok", "SIE OCR reads the sample khata", f"8 lines in {s:.1f} s (the demo server caches this at startup)")
    else:
        say("fail" if not text else "warn", "SIE OCR on the sample khata", f"got {len(entries)} lines, expected 8")


# ------------------------------------------------------------------ Gym + tests
def check_gym() -> None:
    section("Debtor Gym")
    from . import events, gym
    with events.muted():
        r = gym.compare()
    me, bot = r["munshi"], r["reminder_bot"]
    say("ok" if me.guardian_violations == 0 else "fail", "Guardian violations", str(me.guardian_violations))
    got = {"recovery": round(me.recovery_rate, 2), "munshi_sent": me.messages_sent, "bot_sent": bot.messages_sent,
           "munshi_sensitive": me.sensitive_contacts, "bot_sensitive": bot.sensitive_contacts}
    drift = {k: (README_GYM[k], v) for k, v in got.items() if v != README_GYM[k]}
    if drift:
        say("warn", "Gym numbers differ from the README", ", ".join(f"{k}: README {a}, now {b}" for k, (a, b) in drift.items()))
    else:
        say("ok", "Gym matches the README", f"43% recovered · {me.messages_sent} vs {bot.messages_sent} messages · "
                                            f"relationship {me.relationship_score:.2f} vs {bot.relationship_score:.2f}")


def check_tests() -> None:
    section("Tests")
    t = time.perf_counter()
    p = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    last = (p.stdout.strip().splitlines() or ["no output"])[-1]
    say("ok" if p.returncode == 0 else "fail", "pytest", f"{last} ({time.perf_counter() - t:.1f} s)")


# ------------------------------------------------------------------ walkthrough
class Http:
    def __init__(self, base: str) -> None:
        # On Windows "localhost" tries IPv6 first and waits ~2 s per request before IPv4: every scene looks slow.
        self.base = base.replace("://localhost", "://127.0.0.1")
        # The server keeps one session per cookie, so every call here must carry the same cookie.
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())

    def get(self, path: str, timeout: float = 5) -> dict:
        with self.opener.open(self.base + path, timeout=timeout) as r:
            return json.loads(r.read())

    def post(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(self.base + path, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
        with self.opener.open(req, timeout=60) as r:
            return json.loads(r.read())


class InProcess:
    """Same calls, straight to a DemoSession, for when the server isn't running."""
    def __init__(self) -> None:
        from .demo.session import DemoSession
        self.s = DemoSession()

    def post(self, path: str, d: dict) -> dict:
        s = self.s
        {"/api/reset": lambda: s.reset(), "/api/owner": lambda: s.owner_text(d["text"]),
         "/api/debtor": lambda: s.debtor_text(d["debtor_id"], d["text"]), "/api/khata/photo": s.khata_photo,
         "/api/khata/read": s.khata_read, "/api/sms": lambda: s.sms(d["text"]),
         "/api/week": lambda: s.fast_forward()}[path]()
        return s.state()


def check_server(base: str):
    section(f"Demo server ({base})")
    http = Http(base)
    base = http.base                               # the 127.0.0.1 form, for the direct calls below too
    try:
        st = http.get("/api/state")
    except (urllib.error.URLError, OSError):
        say("warn", "Demo server not running", "start it with: python -m munshi.demo  (walkthrough runs in-process instead)")
        return None
    say("ok", "Server answers")
    mode = st.get("sie")
    say("ok" if mode == "live" else "warn", "SIE badge on the page", {"live": "SIE live"}.get(mode, f"{mode}: page shows local fallback"))
    g = st.get("gym", {}).get("state")
    say("ok" if g == "done" else ("fail" if g == "error" else "warn"), "Gym scoreboard on the page",
        g if g != "running" else "still running: wait a few seconds")
    try:
        with urllib.request.urlopen(base + "/api/events", timeout=5) as r:
            ok = r.read(5) == b"retry"
        say("ok" if ok else "fail", "Live agent log stream")
    except (urllib.error.URLError, OSError) as e:
        say("fail", "Live agent log stream", str(e))
    try:
        html = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8")
        img = urllib.request.urlopen(base + "/samples/khata_page.png", timeout=5).read()
        say("ok" if '"A week later"' in html and len(img) > 10_000 else "fail", "Page and khata image load")
    except (urllib.error.URLError, OSError) as e:
        say("fail", "Page and khata image load", str(e))
    try:                                           # the "SIE vs offline" panel: a sample SIE reads right, offline wrong
        sample = http.get("/api/compare/samples")["samples"][1]
        t = time.perf_counter()
        r = http.post("/api/compare", {"text": sample["text"]})
        dt = time.perf_counter() - t
        if mode != "live":
            say("warn", "SIE vs offline panel", "SIE is not live, so the panel shows only the offline read")
        elif r["sie"] and r["sie"]["intent"] == sample["truth"] and r["offline"]["intent"] != sample["truth"]:
            say("ok", "SIE vs offline panel", f"SIE right, offline wrong on the {sample['lang']} sample · {dt:.1f} s")
        else:
            say("warn", "SIE vs offline panel", f"the {sample['lang']} sample no longer shows the difference: pick another")
    except (urllib.error.URLError, OSError, KeyError, IndexError) as e:
        say("fail", "SIE vs offline panel", str(e))
    try:                                           # voice: mic needs SIE (or Google); the brief needs Google or a cached clip
        v = http.get("/api/state").get("voice") or {}
        say("ok" if v.get("mic") else "warn", "Voice notes (mic)",
            "SIE Whisper" if v.get("mic") else "no SIE and no Google key: the mic button is hidden")
        n = len(v.get("samples") or [])
        say("ok" if n else "warn", "Sample voice notes", f"{n} ready" if n else
            "none yet: run python -m munshi.voice make-samples (needs GOOGLE_API_KEY)")
        if v.get("brief"):
            t = time.perf_counter()
            with http.opener.open(base + "/api/voice/brief", timeout=30) as r:
                ok = r.status == 200 and len(r.read()) > 2000
            say("ok" if ok else "fail", "Spoken brief", f"{time.perf_counter() - t:.1f} s")
        else:
            say("warn", "Spoken brief", "no GOOGLE_API_KEY and no cached audio: the play button is hidden")
    except (urllib.error.URLError, OSError) as e:
        say("fail", "Voice", str(e))
    return http


def check_walkthrough(runner) -> None:
    where = "server" if isinstance(runner, Http) else "in-process"
    section(f"Walkthrough, scene by scene ({where})")
    seen, total = 0, 0.0
    try:
        for name, path, payload, must, budget in SCENES:
            t = time.perf_counter()
            st = runner.post(path, payload)
            dt = time.perf_counter() - t
            total += dt
            chat = st["owner_chat"]
            new = " ".join(m["text"] for m in chat[seen:]) if path != "/api/reset" else chat[-1]["text"]
            seen = len(chat)
            missing = [w for w in must if w not in new]
            if "Kuch gadbad" in new or missing:
                say("fail", name, f"missing {missing}" if missing else "server error message in chat")
            elif dt > budget:
                say("warn", name, f"{dt:.1f} s (budget {budget} s): the audience will wait")
            else:
                say("ok", name, f"{dt:.1f} s")
            if name == "Khata read" and st.get("sie") == "live" and "typed transcript" in new:
                say("warn", "  khata was read from the transcript", "SIE is live but OCR returned nothing")
        if not st.get("agent"):
            say("warn", "Owner Agent scenes", "skipped: the agent is not live (SIE down, MUNSHI_AGENT=off, "
                "or this visitor is out of free-text turns), so the tour skips them too")
        else:
            for name, text, must, budget in AGENT_SCENES:
                t = time.perf_counter()
                st = runner.post("/api/owner", {"text": text})
                dt = time.perf_counter() - t
                total += dt
                new = " ".join(m["text"] for m in st["owner_chat"][seen:])
                seen = len(st["owner_chat"])
                missing = [w for w in must if w not in new]
                if "samajh nahi paya" in new:          # the LLM never answered; the parser stepped in
                    say("warn", name, "the agent's LLM did not answer, so the command parser replied")
                    continue
                say("fail" if missing else "warn" if dt > budget else "ok", name,
                    f"missing {missing}: {new[-160:]!r}" if missing else f"{dt:.1f} s")
        say("ok" if total < 40 else "warn", "Whole walkthrough", f"{total:.1f} s of waiting on the server")
    finally:
        runner.post("/api/reset", {})          # leave the demo at scene 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Munshi pre-demo check")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--no-tests", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    global GREEN, AMBER, RED, DIM, END
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        GREEN = AMBER = RED = DIM = END = ""
    elif os.name == "nt":
        os.system("")                              # turns on ANSI colours in older Windows consoles
    print("Munshi pre-demo check")
    check_sie()
    check_gym()
    if not a.no_tests:
        check_tests()
    http = check_server(a.url.rstrip("/"))
    check_walkthrough(http or InProcess())
    fails, warns = results.count("fail"), results.count("warn")
    colour = RED if fails else AMBER if warns else GREEN
    verdict = "NOT READY" if fails else "READY, with warnings" if warns else "READY"
    print(f"\n{colour}{verdict}{END}  {results.count('ok')} ok · {warns} warnings · {fails} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
