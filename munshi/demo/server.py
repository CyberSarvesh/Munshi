"""Tiny stdlib web server for the demo. Binds to 127.0.0.1 only. Run: python -m munshi.demo"""
from __future__ import annotations

import json
import queue
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import events
from .session import KHATA, SAMPLES, DemoSession

STATIC = Path(__file__).parent / "static"
LOCK = threading.Lock()
SESSION: DemoSession | None = None
GYM: dict = {"state": "idle"}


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


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _events(self) -> None:
        """Server-Sent Events: every agent step and SIE call, as it happens."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        q = events.subscribe()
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
        if self.path == "/api/events":
            return self._events()
        m = re.fullmatch(r"/samples/([\w-]+\.png)", self.path)
        if m and (SAMPLES / m.group(1)).is_file():
            body = (SAMPLES / m.group(1)).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=3600")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/state":
            with LOCK:
                return self._json({**SESSION.state(), "gym": GYM})
        if self.path == "/api/gym/start":
            if GYM["state"] in ("idle", "error"):
                threading.Thread(target=_gym_worker, daemon=True).start()
            return self._json(GYM)
        if self.path in ("/", "/index.html"):
            body = (STATIC / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        n = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "bad json"}, 400)
        with LOCK:
            try:
                if self.path == "/api/reset":
                    SESSION.reset()
                elif self.path == "/api/owner":
                    SESSION.owner_text(str(data.get("text", "")))
                elif self.path == "/api/debtor":
                    SESSION.debtor_text(str(data.get("debtor_id", "")), str(data.get("text", "")))
                elif self.path == "/api/khata/photo":
                    SESSION.khata_photo()
                elif self.path == "/api/khata/read":
                    SESSION.khata_read()
                elif self.path == "/api/week":
                    SESSION.fast_forward()
                elif self.path == "/api/sms":
                    SESSION.sms(str(data.get("text", "")))
                else:
                    return self._json({"error": "not found"}, 404)
            except Exception as e:                           # never crash a live demo
                SESSION._say(f"⚠️ Kuch gadbad hui: {type(e).__name__}. Dobara try karein.")
                SESSION._t(f"error -> {type(e).__name__}: {str(e)[:120]}")
            return self._json({**SESSION.state(), "gym": GYM})

    def log_message(self, *a) -> None:
        pass


def main(port: int = 8000) -> None:
    global SESSION
    SESSION = DemoSession()
    threading.Thread(target=_gym_worker, daemon=True).start()
    threading.Thread(target=_warm_ocr, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True                                # open event streams must not block Ctrl+C
    print(f"Munshi demo: http://127.0.0.1:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
