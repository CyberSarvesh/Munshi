"""Real WhatsApp for the demo, through the Twilio sandbox. Off unless the TWILIO_* variables are set.

A judge joins the sandbox from their own phone and plays a debtor:

  judge's phone --WhatsApp--> Twilio --POST /twilio/inbound--> Munshi  (the reply lands in the owner's chat)
  owner taps "1" on the web demo --> the draft also goes to the judge's phone, as a WhatsApp message

Rules, all enforced here and covered by tests:
  * An inbound request must carry a valid Twilio signature, or it is refused and nothing runs.
  * Munshi only ever sends to a number that is a demo player AND has messaged the sandbox number first
    (that is the opt-in). It never messages anybody else, whatever the owner types.
  * At most MAX_PLAYERS numbers, so a public link cannot be used to message a crowd.
  * The keys come from the environment (.env). Nothing here writes them down or logs them.

This module does not touch the demo session: the server passes in a `deliver(debtor_id, text)` function.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

log = logging.getLogger("munshi.whatsapp")

MAX_PLAYERS = 10
MAX_MESSAGE = 1500                      # WhatsApp allows more; a collection nudge never needs it
NUMBER_RE = re.compile(r"^\+\d{8,15}$")
PLAY_RE = re.compile(r"^\s*play\s+(.+?)\s*$", re.I)


def norm_number(s: str | None) -> str | None:
    """'whatsapp:+91 98000 00001' -> '+919800000001'. Anything that is not a phone number -> None."""
    if not s:
        return None
    n = re.sub(r"[\s\-()]", "", s.strip().removeprefix("whatsapp:"))
    return n if NUMBER_RE.match(n) else None


def parse_players(raw: str | None) -> dict[str, str]:
    """'+919800000001=d1,+919800000002=d2' -> {number: debtor_id}. Bad entries are skipped."""
    out: dict[str, str] = {}
    for part in (raw or "").split(","):
        num, _, did = part.partition("=")
        n = norm_number(num)
        if n and did.strip():
            out[n] = did.strip()
    return out


# ---------------------------------------------------------------- Twilio request signature
def signature(auth_token: str, url: str, params: dict[str, str]) -> str:
    """Twilio's X-Twilio-Signature: base64(HMAC-SHA1(token, url + each param name and value, sorted by name))."""
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(auth_token.encode(), data.encode("utf-8"), hashlib.sha1).digest()).decode()


def valid_signature(auth_token: str, url: str, params: dict[str, str], header: str | None) -> bool:
    return bool(header) and hmac.compare_digest(signature(auth_token, url, params), header)


# ---------------------------------------------------------------- config and sending
@dataclass
class Config:
    account_sid: str
    auth_token: str
    from_number: str                                   # 'whatsapp:+14155238886' (the sandbox number)
    public_url: str = ""                               # https://your-host (no trailing slash): Twilio signs this URL
    players: dict[str, str] = field(default_factory=dict)
    open_signup: bool = False                          # let a new number type "play ramesh" to claim a debtor
    stage_key: str = ""                                # if set, /stage needs ?key=...

    @classmethod
    def from_env(cls, env=os.environ) -> "Config | None":
        sid, tok, frm = (env.get(k, "").strip() for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM"))
        if not (sid and tok and frm):
            return None
        return cls(sid, tok, frm if frm.startswith("whatsapp:") else f"whatsapp:{frm}",
                   env.get("MUNSHI_PUBLIC_URL", "").strip().rstrip("/"),
                   parse_players(env.get("MUNSHI_WA_PLAYERS")),
                   env.get("MUNSHI_WA_OPEN_SIGNUP", "false").lower() == "true",
                   env.get("MUNSHI_STAGE_KEY", "").strip())


def twilio_send(cfg: Config, to: str, text: str) -> None:
    """Send one WhatsApp message with Twilio's REST API. Never raises: a demo must not fall over."""
    url = f"https://api.twilio.com/2010-04-01/Accounts/{cfg.account_sid}/Messages.json"
    body = urllib.parse.urlencode({"From": cfg.from_number, "To": f"whatsapp:{to}", "Body": text[:MAX_MESSAGE]}).encode()
    req = urllib.request.Request(url, body)
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{cfg.account_sid}:{cfg.auth_token}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            r.read()
    except (urllib.error.URLError, OSError) as e:
        log.warning("WhatsApp send to %s failed: %s", to[-4:], type(e).__name__)   # never log the full number


# ---------------------------------------------------------------- the hub
class Hub:
    def __init__(self, cfg: Config, sender: Callable[[str, str], None] | None = None,
                 background: bool = True) -> None:
        self.cfg = cfg
        self.players: dict[str, str] = dict(cfg.players)    # number -> debtor id
        self.opted_in: set[str] = set()                     # numbers that have messaged the sandbox number
        self._send = sender or (lambda to, text: twilio_send(cfg, to, text))
        self.background = background
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls, env=os.environ) -> "Hub | None":
        cfg = Config.from_env(env)
        return cls(cfg) if cfg else None

    # -- inbound
    def inbound(self, from_number: str | None, body: str, debtors: list[tuple[str, str, str]],
                deliver: Callable[[str, str], None]) -> str:
        """Handle one message from a phone. `debtors` is [(id, name, shop)]. Returns a notice for that phone, or ''."""
        n = norm_number(from_number)
        text = (body or "").strip()[:2000]
        if not n or not text:
            return ""
        with self._lock:
            play = PLAY_RE.match(text)
            if play and self.cfg.open_signup:
                did = self._find(play.group(1), debtors)
                if not did:
                    return "Munshi demo: I could not find that customer. Try: play ramesh"
                if n not in self.players and len(self.players) >= MAX_PLAYERS:
                    return "Munshi demo: all seats are taken. Please watch the screen."
                self.players[n] = did
                self.opted_in.add(n)
                name = next(x[1] for x in debtors if x[0] == did)
                return f"Munshi demo: you are now {name}. Reply to Munshi's messages like a shopkeeper would."
            if n not in self.players:
                return "Munshi demo: this number is not part of the demo."
            self.opted_in.add(n)                            # they wrote to us first: that is the opt-in
            did = self.players[n]
        deliver(did, text)
        return ""

    @staticmethod
    def _find(query: str, debtors: list[tuple[str, str, str]]) -> str | None:
        q = query.strip().lower()
        for did, name, shop in debtors:
            if q and (q == did.lower() or q in name.lower() or q in shop.lower()):
                return did
        return None

    # -- outbound
    def can_send(self, number: str) -> bool:
        with self._lock:
            return number in self.players and number in self.opted_in

    def outbound(self, debtor_id: str, text: str) -> list[str]:
        """Send `text` to every opted-in player who is playing this debtor. Returns the numbers it went to."""
        with self._lock:
            targets = [n for n, d in self.players.items() if d == debtor_id and n in self.opted_in]
        for n in targets:
            if self.background:
                threading.Thread(target=self._send, args=(n, text[:MAX_MESSAGE]), daemon=True).start()
            else:
                self._send(n, text[:MAX_MESSAGE])
        return targets


def twiml(message: str = "") -> bytes:
    """The reply Twilio expects from a webhook. Empty means: say nothing back."""
    if not message:
        return b'<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
    from xml.sax.saxutils import escape
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{escape(message)}</Message></Response>'.encode("utf-8")


def parse_form(raw: bytes) -> dict[str, str]:
    return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True).items()}

