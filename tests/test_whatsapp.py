"""Real WhatsApp through Twilio: signature, opt-in, player limit, stage session. No network, no Twilio account."""
import http.client
import json
import threading
import urllib.parse

import pytest

from munshi import whatsapp as wa
from munshi.demo import server
from munshi.demo.session import DemoSession

TOKEN = "test-token"
RAMESH, SHARMA = "+919800000001", "+919800000002"
STRANGER = "+919811111111"


# ---------------------------------------------------------------- pure functions
def test_signature_follows_the_algorithm_twilio_documents():
    """URL, then every POST field's name and value sorted by name, HMAC-SHA1 with the auth token, base64.
    Written out longhand here so it does not share code with the implementation."""
    import base64
    import hashlib
    import hmac
    params = {"To": "+18005551212", "CallSid": "CA1234567890ABCDE", "From": "+12349013030", "Digits": "1234"}
    s = "https://mycompany.com/myapp"
    for k in ["CallSid", "Digits", "From", "To"]:
        s += k + params[k]
    want = base64.b64encode(hmac.new(b"12345", s.encode(), hashlib.sha1).digest()).decode()
    assert wa.signature("12345", "https://mycompany.com/myapp", params) == want


def test_signature_checks():
    p = {"From": "whatsapp:+1", "Body": "hi"}
    good = wa.signature(TOKEN, "https://x.test/twilio/inbound", p)
    assert wa.valid_signature(TOKEN, "https://x.test/twilio/inbound", p, good)
    assert not wa.valid_signature(TOKEN, "https://x.test/twilio/inbound", {**p, "Body": "hello"}, good)
    assert not wa.valid_signature("other", "https://x.test/twilio/inbound", p, good)
    assert not wa.valid_signature(TOKEN, "https://x.test/twilio/inbound", p, None)
    assert not wa.valid_signature(TOKEN, "https://x.test/twilio/inbound", p, "")


@pytest.mark.parametrize("raw,want", [("whatsapp:+91 98000 00001", "+919800000001"), ("+919800000001", "+919800000001"),
                                      ("9800000001", None), ("whatsapp:", None), ("", None), (None, None),
                                      ("+91abc", None)])
def test_norm_number(raw, want):
    assert wa.norm_number(raw) == want


def test_parse_players_skips_bad_entries():
    assert wa.parse_players("+919800000001=d1, +919800000002=d2,junk,+91=d3,+919800000004=") == {
        "+919800000001": "d1", "+919800000002": "d2"}


def test_config_needs_all_three_keys():
    full = {"TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": "t", "TWILIO_WHATSAPP_FROM": "+14155238886"}
    assert wa.Config.from_env({}) is None
    for k in full:
        assert wa.Config.from_env({a: b for a, b in full.items() if a != k}) is None
    cfg = wa.Config.from_env({**full, "MUNSHI_WA_PLAYERS": f"{RAMESH}=d1", "MUNSHI_PUBLIC_URL": "https://h.test/"})
    assert cfg.from_number == "whatsapp:+14155238886" and cfg.public_url == "https://h.test"
    assert cfg.players == {RAMESH: "d1"} and not cfg.open_signup


def test_twiml_escapes():
    assert b"&lt;b&gt;" in wa.twiml("<b>") and b"<Message>" not in wa.twiml("")


# ---------------------------------------------------------------- the hub on its own
DEBTORS = [("d1", "Ramesh Kumar", "Kumar General Store"), ("d2", "Sharma ji", "Sharma Traders")]


def hub(**kw):
    sent = []
    cfg = wa.Config("AC1", TOKEN, "whatsapp:+14155238886", players=kw.pop("players", {RAMESH: "d1"}), **kw)
    return wa.Hub(cfg, sender=lambda to, text: sent.append((to, text)), background=False), sent


def test_nothing_is_sent_before_the_player_writes_first():
    h, sent = hub()
    assert h.outbound("d1", "Namaste") == [] and not sent
    h.inbound(RAMESH, "hello", DEBTORS, lambda *a: None)
    assert h.outbound("d1", "Namaste") == [RAMESH] and sent == [(RAMESH, "Namaste")]


def test_only_the_matching_debtors_player_gets_the_message():
    h, sent = hub(players={RAMESH: "d1", SHARMA: "d2"})
    for n in (RAMESH, SHARMA):
        h.inbound(n, "hi", DEBTORS, lambda *a: None)
    h.outbound("d2", "for sharma only")
    assert sent == [(SHARMA, "for sharma only")]


def test_a_stranger_is_refused_and_never_messaged():
    h, sent = hub()
    delivered = []
    note = h.inbound(STRANGER, "hello", DEBTORS, lambda *a: delivered.append(a))
    assert "not part of the demo" in note and not delivered
    assert not h.can_send(STRANGER) and h.outbound("d1", "x") == [] and not sent


def test_open_signup_lets_a_new_number_play_a_debtor_and_is_capped():
    h, sent = hub(players={}, open_signup=True)
    note = h.inbound(STRANGER, "play ramesh", DEBTORS, lambda *a: None)
    assert "you are now Ramesh Kumar" in note and h.players[STRANGER] == "d1" and h.can_send(STRANGER)
    assert "could not find" in h.inbound("+919822222222", "play nobody", DEBTORS, lambda *a: None)
    for i in range(wa.MAX_PLAYERS):                                  # fill the seats
        h.inbound(f"+9198000100{i:02d}", "play sharma", DEBTORS, lambda *a: None)
    assert len(h.players) == wa.MAX_PLAYERS
    assert "all seats are taken" in h.inbound("+919833333333", "play sharma", DEBTORS, lambda *a: None)
    assert "+919833333333" not in h.players


def test_play_does_nothing_when_signup_is_closed():
    h, _ = hub(players={})
    assert "not part of the demo" in h.inbound(STRANGER, "play ramesh", DEBTORS, lambda *a: None)
    assert STRANGER not in h.players


# ---------------------------------------------------------------- over real HTTP
class Browser:
    def __init__(self, port):
        self.port, self.cookie = port, None

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        h = dict(headers or {})
        if self.cookie:
            h["Cookie"] = self.cookie
        c.request(method, path, body, h)
        r = c.getresponse()
        data = r.read()
        sc = r.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        c.close()
        return r.status, data, r

    def api(self, path, payload):
        s, data, _ = self.req("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        return json.loads(data)


def twilio_post(port, hub_, frm, body, sign=True, token=TOKEN):
    params = {"From": f"whatsapp:{frm}", "Body": body, "To": "whatsapp:+14155238886"}
    url = f"http://127.0.0.1:{port}/twilio/inbound"
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if sign:
        headers["X-Twilio-Signature"] = wa.signature(token, url, params)
    return Browser(port).req("POST", "/twilio/inbound", urllib.parse.urlencode(params), headers)


@pytest.fixture()
def live():
    h, sent = hub(players={RAMESH: "d1"})
    srv = server.build_server("127.0.0.1", 0, template=DemoSession(), wa=h)
    port = srv.server_address[1]
    h.cfg.public_url = f"http://127.0.0.1:{port}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield port, h, sent
    srv.shutdown()
    srv.server_close()


def stage_state(port):
    b = Browser(port)
    s, _, r = b.req("GET", f"/stage?key={server.WA.cfg.stage_key}")
    assert s == 302 and r.getheader("Location") == "/"
    return b


def test_unsigned_or_wrongly_signed_requests_run_nothing(live):
    port, h, sent = live
    assert twilio_post(port, h, RAMESH, "Bhai 10 tareekh ko pakka bhej dunga", sign=False)[0] == 403
    assert twilio_post(port, h, RAMESH, "Bhai 10 tareekh ko pakka bhej dunga", token="wrong")[0] == 403
    b = stage_state(port)
    assert b.req("GET", "/api/state")[1] and json.loads(b.req("GET", "/api/state")[1])["debtor_chats"]["d1"] == []
    assert not h.opted_in


def test_a_signed_message_reaches_the_owner_and_opts_the_player_in(live):
    port, h, sent = live
    s, data, _ = twilio_post(port, h, RAMESH, "Bhai 10 tareekh ko pakka bhej dunga")
    assert s == 200 and b"<Response></Response>" in data
    st = json.loads(stage_state(port).req("GET", "/api/state")[1])
    assert st["debtor_chats"]["d1"][-1] == {**st["debtor_chats"]["d1"][-1], "who": "debtor",
                                              "text": "Bhai 10 tareekh ko pakka bhej dunga"}
    assert "10 Dec" in st["owner_chat"][-1]["text"]                   # the promise reached the owner
    assert h.can_send(RAMESH)


def test_owner_approval_also_goes_to_the_phone_only_after_opt_in(live):
    port, h, sent = live
    b = stage_state(port)
    b.api("/api/owner", {"text": "1"})                                # Ramesh gets his nudge; his phone has not written yet
    assert sent == []
    twilio_post(port, h, RAMESH, "hello")
    b.api("/api/reset", {})
    b.api("/api/owner", {"text": "1"})
    assert len(sent) == 1 and sent[0][0] == RAMESH and "Namaste Ramesh" in sent[0][1]


def test_a_stranger_gets_a_notice_and_changes_nothing(live):
    port, h, sent = live
    s, data, _ = twilio_post(port, h, STRANGER, "hello")
    assert s == 200 and b"not part of the demo" in data
    st = json.loads(stage_state(port).req("GET", "/api/state")[1])
    assert all(not c for c in st["debtor_chats"].values()) and not sent


def test_other_visitors_never_see_the_stage_session(live):
    port, h, sent = live
    twilio_post(port, h, RAMESH, "hello bhai")
    other = Browser(port)
    other.req("GET", "/")
    assert json.loads(other.req("GET", "/api/state")[1])["debtor_chats"]["d1"] == []


def test_stage_always_needs_the_key(live):
    port, h, sent = live
    assert server.STAGE_KEY_GENERATED == [h.cfg.stage_key]        # a local run with no key makes one up
    assert Browser(port).req("GET", "/stage")[0] == 404
    assert Browser(port).req("GET", "/stage?key=wrong")[0] == 404
    assert Browser(port).req("GET", "/stage?key=")[0] == 404
    h.cfg.stage_key = "s3cret"
    assert Browser(port).req("GET", "/stage?key=s3cret")[0] == 302
    assert Browser(port).req("GET", "/stage?key=" + server.STAGE_KEY_GENERATED[0])[0] == 404


def test_hosted_without_a_stage_key_leaves_whatsapp_off():
    h, _ = hub(players={RAMESH: "d1"})
    h.cfg.public_url = "https://munshi.example"                   # hosted
    srv = server.build_server("127.0.0.1", 0, template=DemoSession(), wa=h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        assert server.WA is None and server.STORE.stage is None
        assert Browser(port).req("GET", "/stage?key=anything")[0] == 404
        assert Browser(port).req("POST", "/twilio/inbound", "From=x", {})[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_hosted_with_a_stage_key_turns_it_on():
    h, _ = hub(players={RAMESH: "d1"}, stage_key="long-random-key")
    h.cfg.public_url = "https://munshi.example"
    srv = server.build_server("127.0.0.1", 0, template=DemoSession(), wa=h)
    try:
        assert server.WA is h and server.STORE.stage is not None and not server.STAGE_KEY_GENERATED
    finally:
        srv.server_close()


def test_everything_is_off_without_twilio_keys():
    srv = server.build_server("127.0.0.1", 0, template=DemoSession())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        assert server.WA is None and server.STORE.stage is None
        assert Browser(port).req("GET", "/stage")[0] == 404
        assert Browser(port).req("POST", "/twilio/inbound", "From=x", {})[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()
