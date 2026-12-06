"""In-process event bus: agents and the SIE wrapper announce each step as it happens.

The demo server streams these to the browser (Server-Sent Events), so the audience
sees the real work - which SIE model ran, on how many items, how long it took -
while a request is still in flight. Nothing here is required for Munshi to work.
"""
from __future__ import annotations

import queue
import threading
import time
from contextlib import contextmanager

_subs: list[queue.Queue] = []
_lock = threading.Lock()
_local = threading.local()


def subscribe() -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=1000)
    with _lock:
        _subs.append(q)
    return q


def unsubscribe(q: queue.Queue) -> None:
    with _lock:
        if q in _subs:
            _subs.remove(q)


def emit(kind: str, **data) -> None:
    if getattr(_local, "muted", False) or not _subs:
        return
    evt = {"kind": kind, "t": round(time.time(), 3), **data}
    with _lock:
        subs = list(_subs)
    for q in subs:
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
