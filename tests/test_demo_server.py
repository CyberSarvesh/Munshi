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


def test_store_evicts_least_recently_used():
    s = server.SessionStore(DemoSession(), max_sessions=2)
    a, _, _ = s.get(None)
    b, _, _ = s.get(None)
    s.get(a)                                  # a is now the most recently used
    c, _, _ = s.get(None)                     # evicts b
    assert len(s) == 2
    assert s.get(a)[2] is False and s.get(b)[2] is True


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
