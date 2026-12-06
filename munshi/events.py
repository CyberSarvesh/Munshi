"""In-process event bus: agents and the SIE wrapper announce each step as it happens.

The demo server streams these to the browser (Server-Sent Events), so the audience
sees the real work - which SIE model ran, on how many items, how long it took -
while a request is still in flight. Nothing here is required for Munshi to work.

With many visitors, each request runs inside `bind(session_id)`. Events carry that id
internally, and a subscriber created with `subscribe(session_id)` only receives its own.
`subscribe()` with no id receives everything (tests, single-user tools).
"""
from __future__ import annotations

import queue
import threading
import time
from contextlib import contextmanager

_subs: list[tuple[queue.Queue, str | None]] = []
_lock = threading.Lock()
_local = threading.local()


def subscribe(sid: str | None = None) -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=1000)
    with _lock:
        _subs.append((q, sid))
    return q


def unsubscribe(q: queue.Queue) -> None:
    with _lock:
        _subs[:] = [(x, s) for x, s in _subs if x is not q]


def emit(kind: str, **data) -> None:
    if getattr(_local, "muted", False) or not _subs:
        return
    evt = {"kind": kind, "t": round(time.time(), 3), **data}
    sid = getattr(_local, "sid", None)
    with _lock:
        subs = list(_subs)
    for q, want in subs:
        if want is not None and want != sid:      # a scoped subscriber sees only its own session
            continue
        try:
            q.put_nowait(evt)
        except queue.Full:
            pass


@contextmanager
def muted():
    """Silence events from this thread (e.g. the background Debtor Gym run)."""
    prev = getattr(_local, "muted", False)
    _local.muted = True
    try:
        yield
    finally:
        _local.muted = prev


@contextmanager
def bind(sid: str | None):
    """Tag every event emitted by this thread with a session id."""
    prev = getattr(_local, "sid", None)
    _local.sid = sid
    try:
        yield
    finally:
        _local.sid = prev
