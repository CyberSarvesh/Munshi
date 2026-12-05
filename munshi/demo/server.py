"""Tiny stdlib web server for the demo. Binds to 127.0.0.1 only. Run: python -m munshi.demo"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .session import DemoSession

STATIC = Path(__file__).parent / "static"
LOCK = threading.Lock()
SESSION: DemoSession | None = None
GYM: dict = {"state": "idle"}


def _gym_worker() -> None:
    from .. import gym
    GYM["state"] = "running"
    try:
        r = gym.run()
        GYM.update(state="done", summary=r.summary(), recovery=r.recovery_rate, days_to_cash=r.days_to_cash,
                   relationship=r.relationship_score, intent=r.intent_accuracy,
                   recon=r.reconciliation_accuracy, violations=r.guardian_violations, personas=r.per_persona)
    except Exception as e:                                   # keep the demo alive
        GYM.update(state="error", error=str(e)[:200])


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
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
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Munshi demo: http://127.0.0.1:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
