"""Thin wrapper around Superlinked's SIE (encode / score / extract).

Every Munshi capability that needs a small model goes through here, so the
agents never import the SDK directly. If SIE isn't configured, cheap local
fallbacks keep the demo runnable offline - but the real thing is SIE.

SDK reference: https://superlinked.com/docs/reference/sdk
"""
from __future__ import annotations

import functools
import hashlib
import math
import re
import threading
import time
from contextlib import contextmanager
from difflib import SequenceMatcher

from . import events
from .config import settings

_client = None
_down = False            # set when SIE is configured but unreachable: fall back, never crash a demo
_local = threading.local()


@contextmanager
def local_only():
    """Use the local stand-ins in THIS thread only (the demo's "SIE vs offline" panel). Other threads keep SIE."""
    prev = getattr(_local, "off", False)
    _local.off = True
    try:
        yield
    finally:
        _local.off = prev


def _sie():
    global _client, _down
    if getattr(_local, "off", False):
        return None
    if _client is None and not settings.offline and not _down:
        try:
            from sie_sdk import SIEClient  # pip install sie-sdk
            _client = SIEClient(settings.sie_base_url, api_key=settings.sie_api_key)
        except Exception as e:                       # SDK missing or bad config
            _fail(e)
    return _client


def _fail(e: Exception) -> None:
    global _client, _down
    if not _down:
        print(f"[munshi] SIE unavailable ({type(e).__name__}: {str(e)[:80]}). Using local fallbacks.")
    _client, _down = None, True


def is_live() -> bool:
    """True when calls will really go to SIE (configured, reachable). False means the local stand-ins run."""
    return _sie() is not None


def mode() -> str:
    """'live' when SIE answers, 'offline' when not configured, 'fallback' when configured but unreachable."""
    if settings.offline or getattr(_local, "off", False):
        return "offline"
    return "fallback" if _down else "live"


def _announced(op: str, model_attr: str, count):
    """Emit one event per call: which SIE primitive ran, on which model, how many items, how long."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **k):
            t0 = time.perf_counter()
            out = fn(*a, **k)
            events.emit("sie", op=op, model=getattr(settings, model_attr), n=count(*a, **k),
                        ms=round((time.perf_counter() - t0) * 1000), mode=mode())
            return out
        return wrapper
    return deco


def _item(text: str):
    from sie_sdk.types import Item
    return Item(text=text)


# ---------------------------------------------------------------- encode
@_announced("encode", "embed_model", lambda texts, *a, **k: len(texts))
def embed(texts: list[str]) -> list[list[float]]:
    client = _sie()
    if client:
        try:
            res = client.encode(settings.embed_model, [_item(t) for t in texts])
            res = res if isinstance(res, list) else [res]
            return [list(r["dense"]) for r in res]
        except Exception as e:
            _fail(e)
    return [_bag_of_chars(t) for t in texts]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


# ---------------------------------------------------------------- score (rerank)
@_announced("score", "rerank_model", lambda query, docs, *a, **k: len(docs))
def rerank(query: str, docs: list[str], top_k: int = 5) -> list[tuple[int, float]]:
    """Returns [(doc_index, score)] best-first."""
    if not docs:
        return []
    client = _sie()
    if client:
        try:
            res = client.score(settings.rerank_model, query=_item(query),
                               items=[_item(d) for d in docs])
            # item_id looks like "item-3": the position of the item in the request
            out = [(int(re.search(r"(\d+)$", str(s["item_id"])).group(1)), float(s["score"]))
                   for s in res["scores"]]
            return sorted(out, key=lambda x: -x[1])[:top_k]
        except Exception as e:
            _fail(e)
    scored = [(i, _overlap(query, d)) for i, d in enumerate(docs)]
    return sorted(scored, key=lambda x: -x[1])[:top_k]


@_announced("classify", "rerank_model", lambda text, labels, *a, **k: len(labels))
def classify(text: str, label_descriptions: dict[str, str]) -> tuple[str, float]:
    """Zero-shot classification by reranking label descriptions against the text.

    Using the reranker as a classifier means one model handles both retrieval
    and intent detection, and new labels need no retraining.
    """
    labels = list(label_descriptions)
    with events.muted():                     # announced once, as "classify"
        ranked = rerank(text, [label_descriptions[l] for l in labels], top_k=len(labels))
    best_idx, best_score = ranked[0]
    return labels[best_idx], best_score


# ---------------------------------------------------------------- extract
@_announced("extract", "extract_model", lambda *a, **k: 1)
def extract_entities(text: str, labels: list[str]) -> list[dict]:
    """GLiNER-style zero-shot NER: amounts, dates, people, shops, invoice numbers..."""
    client = _sie()
    if client:
        try:
            res = client.extract(settings.extract_model, _item(text), labels=labels)
            return [{"label": e["label"], "text": e["text"], "score": e["score"]}
                    for e in res["entities"]]
        except Exception as e:
            _fail(e)
    return _regex_entities(text, labels)


@_announced("extract", "extract_model", lambda *a, **k: 1)
def extract_structured(text: str, schema: dict, model: str | None = None) -> dict:
    """Schema-guided extraction (e.g. invoice -> {invoice_no, gstin, amount, date})."""
    client = _sie()
    if client:
        try:
            res = client.extract(model or settings.extract_model, _item(text),
                                 labels=list(schema.get("properties", {})),
                                 output_schema=schema)
            return res.get("data") or {}
        except Exception as e:
            _fail(e)
    return {}


_ocr_cache: dict[str, tuple[str, int]] = {}


def ocr(image_bytes: bytes, fmt: str = "png") -> str:
    """Photo / scan -> markdown text via an SIE OCR model. Empty string when offline.

    Results are cached by image hash, so a demo can warm up a slow OCR call once.
    """
    key = hashlib.sha1(image_bytes).hexdigest()
    if key in _ocr_cache:
        text, ms = _ocr_cache[key]
        events.emit("sie", op="ocr", model=settings.ocr_model, n=1, ms=ms, mode="live", cached=True)
        return text
    client = _sie()
    if not client:
        return ""
    from sie_sdk.types import Item
    t0 = time.perf_counter()
    try:
        res = client.extract(settings.ocr_model, Item(images=[{"data": image_bytes, "format": fmt}]))
    except Exception as e:
        _fail(e)
        return ""
    ents = res.get("entities") or []
    text = ents[0]["text"] if ents else ""
    ms = round((time.perf_counter() - t0) * 1000)
    if text:
        _ocr_cache[key] = (text, ms)
    events.emit("sie", op="ocr", model=settings.ocr_model, n=1, ms=ms, mode=mode())
    return text


# ---------------------------------------------------------------- generate (LLM on SIE)
def chat(messages: list[dict], tools: list[dict] | None = None, model: str | None = None,
         temperature: float = 0.2, max_tokens: int = 700, timeout: float = 45) -> dict | None:
    """One OpenAI-style chat completion on an SIE-hosted LLM. Returns the assistant message
    ({"content": ..., "tool_calls": [...]}) or None when SIE is not reachable. Never raises."""
    client = _sie()
    if not client:
        return None
    model = model or settings.agent_model
    t0 = time.perf_counter()
    try:
        res = client.chat_completions(model, messages, tools=tools or None, temperature=temperature,
                                      max_tokens=max_tokens, read_timeout_s=timeout)
    except Exception as e:                    # a slow or failed generation must not take SIE down for the rest
        events.emit("sie", op="generate", model=model, n=len(messages),
                    ms=round((time.perf_counter() - t0) * 1000), mode="error")
        print(f"[munshi] SIE chat failed ({type(e).__name__}: {str(e)[:80]})")
        return None
    msg = res["choices"][0]["message"] if isinstance(res, dict) else res.choices[0].message
    msg = msg if isinstance(msg, dict) else msg.model_dump()
    events.emit("sie", op="generate", model=model, n=len(msg.get("tool_calls") or []) or 1,
                ms=round((time.perf_counter() - t0) * 1000), mode=mode())
    return msg


_stt_cache: dict[str, tuple[str, int]] = {}
WHISPER_LANG = {"hinglish": "hi", "hi": "hi", "mr": "mr", "ta": "ta", "en": "en"}


def transcribe(audio: bytes, fmt: str = "webm", language: str | None = None) -> str:
    """Voice note -> text with an SIE speech model (Whisper). Empty string when SIE is not reachable.

    `language` is the debtor's language (hinglish, hi, mr, ta); it is passed to Whisper as a hint so Hindi
    speech is not written in another script. Results are cached by audio hash, like OCR.
    """
    key = hashlib.sha1(audio).hexdigest() + (language or "")
    if key in _stt_cache:
        text, ms = _stt_cache[key]
        events.emit("sie", op="transcribe", model=settings.stt_model, n=1, ms=ms, mode="live", cached=True)
        return text
    client = _sie()
    if not client:
        return ""
    from sie_sdk.types import Item
    t0 = time.perf_counter()
    opts = {"language": WHISPER_LANG[language]} if language in WHISPER_LANG else None
    try:
        res = client.extract(settings.stt_model, Item(audio={"data": audio, "format": fmt}), options=opts)
    except Exception as e:
        _fail(e)
        return ""
    text = ((res.get("data") or {}).get("text") or "").strip()
    ms = round((time.perf_counter() - t0) * 1000)
    if text:
        _stt_cache[key] = (text, ms)
    events.emit("sie", op="transcribe", model=settings.stt_model, n=1, ms=ms, mode=mode())
    return text


# ---------------------------------------------------------------- offline fallbacks
def _bag_of_chars(text: str, dim: int = 256) -> list[float]:
    v = [0.0] * dim
    t = re.sub(r"\s+", " ", text.lower())
    for i in range(len(t) - 2):
        v[hash(t[i:i + 3]) % dim] += 1.0
    return v


def _overlap(a: str, b: str) -> float:
    ta, tb = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    jacc = len(ta & tb) / (len(ta | tb) or 1)
    return 0.7 * jacc + 0.3 * SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _regex_entities(text: str, labels: list[str]) -> list[dict]:
    out = []
    if "amount" in labels:
        for m in re.finditer(r"(?:rs\.?|₹|inr)\s?([\d,]+(?:\.\d+)?)", text, re.I):
            out.append({"label": "amount", "text": m.group(1).replace(",", ""), "score": 0.6})
    if "invoice_number" in labels:
        for m in re.finditer(r"\b(?:inv|bill)[\s#-]*(\d+)\b", text, re.I):
            out.append({"label": "invoice_number", "text": m.group(1), "score": 0.6})
    return out
