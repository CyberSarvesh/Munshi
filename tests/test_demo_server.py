"""Hosted demo: every visitor has their own chat and live log. Real HTTP on a free local port, no SIE."""
import http.client
import json
import threading

import pytest

from munshi import events
from munshi.demo import server
from munshi.demo.session import DemoSession


class Visitor:
    """A browser: keeps its cookie between requests."""

    def __init__(self, port):
        self.port, self.cookie = port, None

    def call(self, method, path, body=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        headers = {"Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        c.request(method, path, raw if raw is not None else (json.dumps(body) if body is not None else None), headers)
        r = c.getresponse()
        data = r.read()
        sc = r.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        self.last_set_cookie = sc
        c.close()
        return r.status, (json.loads(data) if r.getheader("Content-Type", "").startswith("application/json") else data)


@pytest.fixture()
def port():                                   # function scope: the autouse offline_sie fixture is active
    srv = server.build_server("127.0.0.1", 0, template=DemoSession())
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_two_visitors_have_separate_chats(port):
    a, b = Visitor(port), Visitor(port)
    a.call("GET", "/")
    b.call("GET", "/")
    assert a.cookie != b.cookie
    _, sa = a.call("POST", "/api/owner", {"text": "why 1"})
    _, sb = b.call("GET", "/api/state")
    assert len(sa["owner_chat"]) > 1 and len(sb["owner_chat"]) == 1


def test_reset_in_one_leaves_the_other_alone(port):
    a, b = Visitor(port), Visitor(port)
    a.call("GET", "/")
    b.call("GET", "/")
    b.call("POST", "/api/owner", {"text": "why 1"})
    _, sb = b.call("GET", "/api/state")
    n = len(sb["owner_chat"])
    _, sa = a.call("POST", "/api/reset", {})
    _, sb2 = b.call("GET", "/api/state")
    assert len(sa["owner_chat"]) == 1 and len(sb2["owner_chat"]) == n > 1


def test_cookie_is_httponly_and_only_set_once(port):
    v = Visitor(port)
    v.call("GET", "/")
    assert "HttpOnly" in v.last_set_cookie and "SameSite=Lax" in v.last_set_cookie
    v.call("GET", "/api/state")
    assert v.last_set_cookie is None


def test_made_up_cookie_is_not_adopted(port):
    v = Visitor(port)
    v.cookie = "munshi_sid=attacker-chosen"
    v.call("GET", "/api/state")
    assert v.cookie != "munshi_sid=attacker-chosen" and "munshi_sid=" in v.cookie


def test_oversized_and_bad_bodies_are_refused(port):
    v = Visitor(port)
    assert v.call("POST", "/api/owner", raw="x" * (server.MAX_BODY + 1))[0] == 413
    assert v.call("POST", "/api/owner", raw="{not json")[0] == 400
    assert v.call("POST", "/api/owner", raw="[1,2]")[0] == 400


def test_bots_and_health_checks_cannot_push_a_visitor_out(port):
    real = Visitor(port)
    real.call("GET", "/")
    real.call("POST", "/api/owner", {"text": "why 1"})
    _, before = real.call("GET", "/api/state")
    for _ in range(100):                                      # crawlers, link previews, load-balancer pings
        Visitor(port).call("GET", "/")
    assert len(server.STORE) == 1
    _, after = real.call("GET", "/api/state")
    assert after["owner_chat"] == before["owner_chat"] and len(after["owner_chat"]) > 1


def test_a_full_server_gives_extra_visitors_a_look_only_demo(monkeypatch):
    srv = server.build_server("127.0.0.1", 0, template=DemoSession(), max_sessions=1)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        a, b = Visitor(port), Visitor(port)
        for v in (a, b):
            v.call("GET", "/")
        a.call("POST", "/api/owner", {"text": "why 1"})
        status, state = b.call("GET", "/api/state")
        assert status == 200 and len(state["owner_chat"]) == 1                 # sees a fresh 8 AM, not a's chat
        assert b.call("POST", "/api/owner", {"text": "1"})[0] == 503            # but cannot act yet
        _, mine = a.call("GET", "/api/state")
        assert len(mine["owner_chat"]) > 1                                      # a was not thrown out
    finally:
        srv.shutdown()
        srv.server_close()


def test_new_visitor_is_instant_and_makes_no_sie_call(port, monkeypatch):
    from munshi import sie
    calls = []
    monkeypatch.setattr(sie, "embed", lambda *a, **k: calls.append(1) or [])
    Visitor(port).call("GET", "/")
    assert not calls


def test_events_reach_only_the_session_that_caused_them():
    qa, qb, qall = events.subscribe("a"), events.subscribe("b"), events.subscribe()
    try:
        with events.bind("a"):
            events.emit("trace", n=1, line="for a")
        with events.bind("b"):
            events.emit("trace", n=1, line="for b")
        events.emit("trace", n=2, line="nobody")
        assert [e["line"] for e in _drain(qa)] == ["for a"]
        assert [e["line"] for e in _drain(qb)] == ["for b"]
        assert len(_drain(qall)) == 3
    finally:
        for q in (qa, qb, qall):
            events.unsubscribe(q)


def test_event_does_not_leak_the_session_id():
    q = events.subscribe("a")
    try:
        with events.bind("a"):
            events.emit("trace", n=1, line="x")
        assert "sid" not in q.get_nowait()
    finally:
        events.unsubscribe(q)


def _drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


# ------------------------------------------------------------------ the store
class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def test_store_evicts_only_a_visitor_who_has_been_idle_a_while():
    clock = Clock()
    s = server.SessionStore(DemoSession(), max_sessions=2, clock=clock, min_idle=300)
    a, _, _ = s.get(None)
    b, _, _ = s.get(None)
    clock.t = 400
    s.get(a)                                  # a is active again; b has been idle 400 s
    c, _, _ = s.get(None)                     # needs a seat: b goes
    assert len(s) == 2 and c not in (a, b)
    assert s.get(a)[2] is False and s.knows(c) and not s.knows(b)


def test_when_everyone_is_active_a_newcomer_gets_the_shared_read_only_session():
    clock = Clock()
    tpl = DemoSession()
    s = server.SessionStore(tpl, max_sessions=2, clock=clock, min_idle=300)
    a, ea, _ = s.get(None)
    b, eb, _ = s.get(None)
    clock.t = 10
    sid, entry, set_cookie = s.get(None)
    assert sid is None and set_cookie is False and s.is_shared(entry)
    assert len(s) == 2 and s.knows(a) and s.knows(b)          # nobody was thrown out
    assert s.get(None)[1] is entry                            # the same shared session for every extra visitor
    clock.t = 1000                                            # a seat frees up as visitors go idle
    assert not s.is_shared(s.get(None)[1])


def test_the_page_issues_an_id_but_costs_no_session():
    s = server.SessionStore(DemoSession(), max_sessions=2)
    sid = s.issue()
    assert len(s) == 0 and s.knows(sid)
    got, entry, set_cookie = s.get(sid)                       # first API call with that cookie
    assert got == sid and set_cookie is False and len(s) == 1
    assert s.get("not-issued")[0] != "not-issued"             # unknown ids are never adopted


def test_issued_ids_are_bounded():
    s = server.SessionStore(DemoSession(), max_issued=10)
    for _ in range(100):
        s.issue()
    assert len(s._issued) == 10


def test_store_expires_idle_sessions():
    clock = Clock()
    s = server.SessionStore(DemoSession(), ttl=100, clock=clock)
    sid, _, _ = s.get(None)
    clock.t = 99
    assert s.get(sid)[2] is False
    clock.t = 99 + 101
    assert s.get(sid)[2] is True and len(s) == 1


def test_forked_sessions_are_independent_of_each_other_and_the_template():
    tpl = DemoSession()
    _, e1, _ = server.SessionStore(tpl).get(None)
    e1.session.owner_text("why 1")
    e1.session.debtor_text("d1", "Bhai 10 tareekh ko pakka bhej dunga")
    assert len(tpl.owner_chat) == 1 and not tpl.debtor_chats["d1"]
    fresh = tpl.fork()
    assert len(fresh.owner_chat) == 1
    fresh.reset()
    assert len(fresh.owner_chat) == 1 and len(tpl._snap["owner_chat"]) == 1


def test_default_bind_is_loopback():
    import inspect
    assert inspect.signature(server.build_server).parameters["host"].default == "127.0.0.1"


def test_voice_note_upload_and_limits(port, monkeypatch):
    from munshi import sie as sie_mod
    monkeypatch.setattr(sie_mod, "transcribe", lambda audio, fmt, lang: "Bhai 10 tareekh ko pakka bhej dunga")
    v = Visitor(port)
    v.call("GET", "/")
    st, body = v.call("POST", "/api/voice?debtor=d1&fmt=webm", raw=b"\x1a\x45\xdf\xa3 fake webm")
    assert st == 200 and body["debtor_chats"]["d1"][-1]["voice"]["engine"] == "sie"
    assert "promise kiya hai" in body["owner_chat"][-1]["text"]
    assert v.call("POST", "/api/voice?debtor=zz&fmt=webm", raw=b"x")[0] == 400        # unknown debtor
    assert v.call("POST", "/api/voice?debtor=d1&fmt=exe", raw=b"x")[0] == 400         # unknown format
    assert v.call("POST", "/api/voice?debtor=d1&fmt=webm", raw=b"")[0] == 413         # empty


def test_spoken_brief_without_google_is_a_clean_404(port, monkeypatch):
    from munshi import voice
    monkeypatch.setattr(voice, "speak", lambda text, lang="hi-IN": None)
    v = Visitor(port)
    v.call("GET", "/")
    st, body = v.call("GET", "/api/voice/brief")
    assert st == 404 and "GOOGLE_API_KEY" in body["message"]


def test_page_and_its_files_are_served(port):
    v = Visitor(port)
    for path in ("/", "/?scene=8", "/index.html?scene=1"):         # a link to a scene opens the page too
        status, body = v.call("GET", path)
        assert status == 200 and b'<script defer src="/static/js/main.js">' in body
    for path in ("/static/css/app.css", "/static/js/chain.js"):
        status, body = v.call("GET", path)
        assert status == 200 and body
    for path in ("/static/../server.py", "/static/js/../../server.py", "/static/index.html", "/static/js/nope.js"):
        status, _ = v.call("GET", path)
        assert status == 404


def test_health_check_takes_no_session_and_sets_no_cookie(port):
    """Uptime pings hit /healthz every few minutes: they must never use up a visitor's seat."""
    before = len(server.STORE)
    for _ in range(5):
        v = Visitor(port)
        status, body = v.call("GET", "/healthz")
        assert status == 200 and body == {"ok": True}
        assert v.last_set_cookie is None
    assert len(server.STORE) == before
