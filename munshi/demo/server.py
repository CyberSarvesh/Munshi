"""Tiny stdlib web server for the demo. Run: python -m munshi.demo

Every visitor gets their own DemoSession (chat, ledger, live log), picked by a random cookie.
New sessions are copies of one 8 AM snapshot, so they appear instantly and cost no SIE call.
At most MUNSHI_MAX_SESSIONS are kept (least recently used goes first); idle ones expire.

Binds 127.0.0.1:8000 by default. To host it, set HOST=0.0.0.0 and PORT (see the Dockerfile).
All data is mock and nothing is ever sent anywhere, so a public link exposes no real data.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import re
import secrets
import threading
import time
from collections import OrderedDict
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import events, sie, voice, whatsapp
from . import compare as compare_mod
from .session import KHATA, SAMPLES, DemoSession

STATIC = Path(__file__).parent / "static"
COOKIE = "munshi_sid"
MAX_BODY = 64 * 1024            # bytes; the demo only ever posts short JSON
MAX_TEXT = 2000                 # characters per message
GYM: dict = {"state": "idle"}   # one shared result: the Gym is deterministic and the same for everyone


# ------------------------------------------------------------------ sessions
class Entry:
    __slots__ = ("session", "lock", "last")

    def __init__(self, session: DemoSession, now: float) -> None:
        self.session, self.lock, self.last = session, threading.Lock(), now


class SessionStore:
    """sid -> DemoSession. Bounded, with an idle timeout. The sid is always generated here.

    Opening the page only *issues* a sid (a few bytes). The session itself is made on the first API call that
    carries it, so crawlers, link-preview bots and health checks never use up a seat. A seat is taken from
    another visitor only if that visitor has been idle for `min_idle` seconds; when everyone is active the
    newcomer gets one shared, read-only session instead of throwing a live visitor out.
    """

    def __init__(self, template: DemoSession, max_sessions: int = 50, ttl: float = 1800,
                 clock=time.monotonic, min_idle: float = 300, max_issued: int = 5000) -> None:
        self.template, self.max, self.ttl, self.clock = template, max_sessions, ttl, clock
        self.min_idle, self.max_issued = min_idle, max_issued
        self._d: OrderedDict[str, Entry] = OrderedDict()
        self._issued: OrderedDict[str, float] = OrderedDict()    # sids handed out, no session yet
        self._lock = threading.Lock()
        self.shared: Entry | None = None         # read-only fallback when every seat is busy
        self.stage: Entry | None = None          # the one session real WhatsApp phones are attached to
        self.stage_sid: str | None = None

    def __len__(self) -> int:
        return len(self._d)

    def issue(self) -> str:
        """A new sid for a page view. Costs no session."""
        sid = secrets.token_urlsafe(16)
        with self._lock:
            self._issued[sid] = self.clock()
            while len(self._issued) > self.max_issued:
                self._issued.popitem(last=False)
        return sid

    def knows(self, sid: str | None) -> bool:
        with self._lock:
            return bool(sid) and (sid in self._d or sid in self._issued or sid == self.stage_sid)

    def is_shared(self, entry: Entry) -> bool:
        return entry is self.shared and entry is not None

    def make_stage(self) -> str:
        """Create the WhatsApp 'stage' session. It is never evicted and never expires."""
        self.stage_sid = secrets.token_urlsafe(16)
        self.stage = Entry(self.template.fork(), self.clock())
        return self.stage_sid

    def get(self, sid: str | None) -> tuple[str | None, Entry, bool]:
        """Returns (sid, entry, set_cookie).

        A sid we issued gets its session now, and the browser already has the cookie. An unknown or expired sid
        is never adopted: the visitor gets a NEW sid. If all seats are busy the entry is the shared read-only
        session and the sid is None (no cookie is set, so the next call tries again).
        """
        if sid and self.stage is not None and sid == self.stage_sid:
            return sid, self.stage, False
        now = self.clock()
        with self._lock:
            for k in [k for k, e in self._d.items() if now - e.last > self.ttl]:
                del self._d[k]
            if sid and sid in self._d:
                e = self._d[sid]
                e.last = now
                self._d.move_to_end(sid)
                return sid, e, False
            if len(self._d) >= self.max:
                oldest = next(iter(self._d))
                if now - self._d[oldest].last <= self.min_idle:      # everyone is active: do not evict anybody
                    if self.shared is None:
                        self.shared = Entry(self.template.fork(), now)
                    return None, self.shared, False
                del self._d[oldest]
            issued = bool(sid) and self._issued.pop(sid, None) is not None
            new_sid = sid if issued else secrets.token_urlsafe(16)
            self._d[new_sid] = Entry(self.template.fork(), now)
            return new_sid, self._d[new_sid], not issued


STORE: SessionStore | None = None
WA: whatsapp.Hub | None = None       # real WhatsApp through Twilio; None unless the TWILIO_* variables are set
STAGE_KEY_GENERATED: list[str] = []  # a key made up at startup for a local run (printed once, never stored)
log = logging.getLogger("munshi.demo")


def shown_url(host: str, port: int) -> str:
    return f"http://{'127.0.0.1' if host in ('0.0.0.0', '') else host}:{port}"


# ------------------------------------------------------------------ background work
def _gym_worker() -> None:
    from .. import gym
    GYM["state"] = "running"
    try:
        with events.muted():                                 # keep the live event stream for the demo
            both = gym.compare()
        r = both["munshi"]
        GYM.update(state="done", summary=r.summary(), recovery=r.recovery_rate, days_to_cash=r.days_to_cash,
                   relationship=r.relationship_score, intent=r.intent_accuracy,
                   recon=r.reconciliation_accuracy, violations=r.guardian_violations, personas=r.per_persona,
                   sent=r.messages_sent, sensitive=r.sensitive_contacts, baseline=both["reminder_bot"].as_dict())
    except Exception as e:                                   # keep the demo alive
        GYM.update(state="error", error=str(e)[:200])


def _warm_ocr() -> None:
    """OCR the demo khata once in the background (it takes seconds); the scene then reads the cached text."""
    from .. import sie
    if sie.mode() == "live":
        with events.muted():
            sie.ocr(KHATA.read_bytes(), "png")


# ------------------------------------------------------------------ http
class Handler(BaseHTTPRequestHandler):
    _set_sid: str | None = None

    # -- session and headers
    def _cookie_sid(self) -> str | None:
        raw = self.headers.get("Cookie")
        if raw:
            try:
                c = SimpleCookie(raw).get(COOKIE)
                return c.value if c else None
            except Exception:
                return None
        return None

    def _session(self) -> tuple[str | None, Entry]:
        sid = self._cookie_sid()
        sid, entry, set_cookie = STORE.get(sid)
        self._set_sid = sid if set_cookie else None
        return sid, entry

    def _headers(self, code: int, ctype: str, length: int | None = None, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if self._set_sid:
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            self.send_header("Set-Cookie", f"{COOKIE}={self._set_sid}; Path=/; HttpOnly; SameSite=Lax"
                                           f"; Max-Age=86400{secure}")
        self.end_headers()

    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._headers(code, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def _state(self, sid: str, entry: Entry) -> dict:
        with entry.lock, events.bind(sid):
            return {**entry.session.state(), "gym": GYM}

    # -- live log, one stream per visitor
    def _events(self) -> None:
        """Server-Sent Events: this visitor's agent steps and SIE calls, as they happen."""
        sid, _ = self._session()
        self._headers(200, "text/event-stream; charset=utf-8", extra={"Cache-Control": "no-cache"})
        q = events.subscribe(sid or "shared")           # never the unscoped stream: that would show everyone's log
        try:
            self.wfile.write(b"retry: 2000\n\n")
            self.wfile.flush()
            while True:
                try:
                    evt = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(evt, ensure_ascii=False)}\n\n".encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            events.unsubscribe(q)

    def do_GET(self) -> None:
        self._set_sid = None
        if self.path == "/api/events":
            return self._events()
        if self.path == "/healthz":                     # for uptime pings: no session, no cookie, a few bytes
            return self._send(b'{"ok":true}', "application/json", {"Cache-Control": "no-store"})
        m = re.fullmatch(r"/samples/((?:voice/)?[\w-]+\.(png|mp3))", self.path)
        if m and (SAMPLES / m.group(1)).is_file():
            body = (SAMPLES / m.group(1)).read_bytes()
            return self._send(body, "image/png" if m.group(2) == "png" else "audio/mpeg", {"Cache-Control": "max-age=3600"})
        m = re.fullmatch(r"/static/(css/[\w-]+\.css|js/[\w-]+\.js)(?:\?[\w=.-]*)?", self.path)
        if m and (STATIC / m.group(1)).is_file():         # only names from the pattern: no "..", no other folders
            ctype = "text/css" if m.group(1).endswith(".css") else "text/javascript"
            return self._send((STATIC / m.group(1)).read_bytes(), f"{ctype}; charset=utf-8", {"Cache-Control": "no-cache"})
        if self.path == "/api/voice/brief":
            sid, entry = self._session()
            with entry.lock, events.bind(sid):
                text = entry.session.spoken_brief()
                audio = voice.speak(text) if text else None
            if not audio:
                return self._json({"error": "no voice", "message": "Text-to-speech is not set up (GOOGLE_API_KEY)."}, 404)
            return self._send(audio, "audio/mpeg", {"Cache-Control": "no-store"})
        if self.path == "/api/state":
            sid, entry = self._session()
            return self._json(self._state(sid, entry))
        if self.path == "/api/compare/samples":
            return self._json({"samples": compare_mod.SAMPLES, "held_out": compare_mod.HELD_OUT, "live": sie.is_live()})
        if self.path == "/api/gym/start":
            if GYM["state"] in ("idle", "error"):
                threading.Thread(target=_gym_worker, daemon=True).start()
            return self._json(GYM)
        if self.path.split("?")[0] in ("/", "/index.html"):   # "/?scene=8" opens the demo at a scene
            # The cookie is set on the page load, before any API call, but no session is made yet:
            # bots and health checks that only fetch the page cost a few bytes, not a seat.
            if not STORE.knows(self._cookie_sid()):
                self._set_sid = STORE.issue()
            return self._send((STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        if self.path.split("?")[0] == "/stage":
            return self._stage()
        self._json({"error": "not found"}, 404)

    # -- real WhatsApp (Twilio sandbox)
    def _stage(self) -> None:
        """Open the browser on the session that WhatsApp phones talk to: GET /stage?key=... then it goes to /."""
        key = parse_qs_one(self.path, "key")
        # The key is always required: this page drives the session that is wired to real phones.
        if WA is None or STORE.stage is None or not WA.cfg.stage_key or not secrets.compare_digest(
                key.encode(), WA.cfg.stage_key.encode()):
            return self._json({"error": "not found"}, 404)
        self._set_sid = STORE.stage_sid
        self._headers(302, "text/plain", 0, {"Location": "/"})

    def _public_url(self) -> str:
        if WA.cfg.public_url:
            return WA.cfg.public_url
        proto = self.headers.get("X-Forwarded-Proto") or "http"
        return f"{proto}://{self.headers.get('Host', '')}"

    def _twilio_inbound(self) -> None:
        if WA is None or STORE.stage is None:
            return self._json({"error": "not found"}, 404)
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json({"error": "too large"}, 413)
        params = whatsapp.parse_form(self.rfile.read(n))
        if not whatsapp.valid_signature(WA.cfg.auth_token, self._public_url() + self.path, params,
                                        self.headers.get("X-Twilio-Signature")):
            return self._json({"error": "bad signature"}, 403)        # nothing runs for a request Twilio did not sign
        stage, sid = STORE.stage, STORE.stage_sid

        def deliver(did: str, text: str) -> None:
            with stage.lock, events.bind(sid):
                stage.session.debtor_text(did, text)

        debtors = [(d.id, d.name, d.shop) for d in stage.session.debtors]
        notice = WA.inbound(params.get("From"), params.get("Body", ""), debtors, deliver)
        self._send(whatsapp.twiml(notice), "text/xml; charset=utf-8")

    def _voice_note(self) -> None:
        """POST /api/voice?debtor=d1&fmt=webm with the raw recording as the body (the browser's MediaRecorder)."""
        self._set_sid = None
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > voice.MAX_AUDIO:
            return self._json({"error": "bad size", "message": "Voice note is empty or too long."}, 413)
        audio = self.rfile.read(n)
        did, fmt = parse_qs_one(self.path, "debtor"), parse_qs_one(self.path, "fmt") or "webm"
        if fmt not in ("webm", "ogg", "wav", "mp3", "mp4", "m4a"):
            return self._json({"error": "bad format"}, 400)
        sid, entry = self._session()
        if STORE.is_shared(entry):
            return self._json({"error": "busy", "message": "The demo is full right now. Try again in a minute."}, 503)
        S = entry.session
        if did not in {d.id for d in S.debtors}:
            return self._json({"error": "bad debtor"}, 400)
        with entry.lock, events.bind(sid):
            try:
                S.debtor_voice(did, audio, fmt)
            except Exception as e:                           # never crash a live demo
                S._say(f"⚠️ Kuch gadbad hui: {type(e).__name__}. Dobara try karein.")
                S._t(f"error -> {type(e).__name__}: {str(e)[:120]}")
            state = {**S.state(), "gym": GYM}
        return self._json(state)

    def _send(self, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self._headers(200, ctype, len(body), extra)
        self.wfile.write(body)

    def do_POST(self) -> None:
        self._set_sid = None
        if self.path == "/twilio/inbound":
            return self._twilio_inbound()
        if self.path.split("?")[0] == "/api/voice":
            return self._voice_note()
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json({"error": "too large"}, 413)
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "bad json"}, 400)
        if not isinstance(data, dict):
            return self._json({"error": "bad json"}, 400)
        text = str(data.get("text", ""))[:MAX_TEXT]
        sid, entry = self._session()
        if self.path == "/api/compare":       # reads one reply twice; changes no session, so the shared one may use it
            with events.bind(sid or "shared"):
                return self._json(compare_mod.compare(text))
        if STORE.is_shared(entry):          # every seat is busy: the shared demo is look-only
            return self._json({"error": "busy", "message": "The demo is full right now. Try again in a minute."}, 503)
        S = entry.session
        # On the WhatsApp stage session, anything Munshi says to a debtor is also sent to that debtor's phone.
        relay = WA is not None and entry is STORE.stage
        with entry.lock, events.bind(sid):
            before = {d: len(c) for d, c in S.debtor_chats.items()} if relay else {}   # inside the lock: no race
            try:
                if self.path == "/api/reset":
                    S.reset()
                elif self.path == "/api/owner":
                    S.owner_text(text)
                elif self.path == "/api/debtor":
                    S.debtor_text(str(data.get("debtor_id", "")), text)
                elif self.path == "/api/khata/photo":
                    S.khata_photo()
                elif self.path == "/api/khata/read":
                    S.khata_read()
                elif self.path == "/api/week":
                    S.fast_forward()
                elif self.path == "/api/sms":
                    S.sms(text)
                elif self.path == "/api/voice/sample":
                    smp = voice.sample(str(data.get("id", "")))
                    if smp:
                        S.debtor_voice(smp[0]["debtor"], smp[1], "mp3", f"/samples/voice/{smp[0]['id']}.mp3")
                else:
                    return self._json({"error": "not found"}, 404)
            except Exception as e:                           # never crash a live demo
                S._say(f"⚠️ Kuch gadbad hui: {type(e).__name__}. Dobara try karein.")
                S._t(f"error -> {type(e).__name__}: {str(e)[:120]}")
            state = {**S.state(), "gym": GYM}
            sent = ([(d, m["text"]) for d, c in S.debtor_chats.items() for m in c[before.get(d, 0):]
                     if m["who"] == "business"] if relay else [])
        for did, text in sent:
            WA.outbound(did, text)                  # only to players who opted in; see whatsapp.Hub
        return self._json(state)

    def log_message(self, *a) -> None:
        pass


def parse_qs_one(path: str, name: str) -> str:
    from urllib.parse import parse_qs, urlsplit
    return (parse_qs(urlsplit(path).query).get(name) or [""])[0]


def build_server(host: str = "127.0.0.1", port: int = 8000, template: DemoSession | None = None,
                 max_sessions: int | None = None, wa: whatsapp.Hub | None = None) -> ThreadingHTTPServer:
    """Create the server and its session store. Used by main() and by tests (port 0 = any free port).
    `wa` is the WhatsApp hub; by default it is built from TWILIO_* variables, and None when they are not set."""
    global STORE, WA
    STORE = SessionStore(template or DemoSession(),
                         max_sessions or int(os.getenv("MUNSHI_MAX_SESSIONS", "50")),
                         float(os.getenv("MUNSHI_SESSION_TTL", "1800")))
    WA = wa or whatsapp.Hub.from_env()
    STAGE_KEY_GENERATED[:] = []
    if WA and not WA.cfg.stage_key:
        if WA.cfg.public_url:
            # A public address with no key would let anyone who finds /stage approve messages that go to real phones.
            log.warning("WhatsApp is OFF: MUNSHI_PUBLIC_URL is set but MUNSHI_STAGE_KEY is not. "
                        "Set MUNSHI_STAGE_KEY to a long random string to turn it on.")
            WA = None
        else:                                                # local run: make a key up and print it at startup
            WA.cfg.stage_key = secrets.token_urlsafe(9)
            STAGE_KEY_GENERATED.append(WA.cfg.stage_key)
    if WA:
        STORE.make_stage()
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True                                # open event streams must not block Ctrl+C
    return srv


def main(port: int | None = None, host: str | None = None) -> None:
    host = host or os.getenv("HOST", "127.0.0.1")
    port = port or int(os.getenv("PORT", "8000"))
    srv = build_server(host, port)
    threading.Thread(target=_gym_worker, daemon=True).start()
    threading.Thread(target=_warm_ocr, daemon=True).start()
    shown = "127.0.0.1" if host in ("0.0.0.0", "") else host
    print(f"Munshi demo: http://{shown}:{port}" + ("   (listening on all interfaces)" if host == "0.0.0.0" else ""))
    if WA:
        key = f"?key={STAGE_KEY_GENERATED[0]}" if STAGE_KEY_GENERATED else "?key=<your MUNSHI_STAGE_KEY>"
        print(f"WhatsApp: on. Webhook path /twilio/inbound. Open the stage session at {shown_url(host, port)}/stage{key}. "
              f"Players: {len(WA.players)}{', open signup (play <name>)' if WA.cfg.open_signup else ''}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
