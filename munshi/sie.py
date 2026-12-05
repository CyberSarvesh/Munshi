"""Thin wrapper around Superlinked's SIE (encode / score / extract).

Every Munshi capability that needs a small model goes through here, so the
agents never import the SDK directly. If SIE isn't configured, cheap local
fallbacks keep the demo runnable offline - but the real thing is SIE.

SDK reference: https://superlinked.com/docs/reference/sdk
"""
from __future__ import annotations

import math
import re
from difflib import SequenceMatcher

from .config import settings

_client = None


def _sie():
    global _client
    if _client is None and not settings.offline:
        from sie_sdk import SIEClient  # pip install sie-sdk
        _client = SIEClient(settings.sie_base_url, api_key=settings.sie_api_key)
    return _client


def _item(text: str):
    from sie_sdk.types import Item
    return Item(text=text)


# ---------------------------------------------------------------- encode
def embed(texts: list[str]) -> list[list[float]]:
    client = _sie()
    if client:
        res = client.encode(settings.embed_model, [_item(t) for t in texts])
        res = res if isinstance(res, list) else [res]
        return [list(r["dense"]) for r in res]
    return [_bag_of_chars(t) for t in texts]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


# ---------------------------------------------------------------- score (rerank)
def rerank(query: str, docs: list[str], top_k: int = 5) -> list[tuple[int, float]]:
    """Returns [(doc_index, score)] best-first."""
    if not docs:
        return []
    client = _sie()
    if client:
        res = client.score(settings.rerank_model, query=_item(query),
                           items=[_item(d) for d in docs])
        # item_id looks like "item-3": the position of the item in the request
        out = [(int(re.search(r"(\d+)$", str(s["item_id"])).group(1)), float(s["score"]))
               for s in res["scores"]]
        return sorted(out, key=lambda x: -x[1])[:top_k]
    scored = [(i, _overlap(query, d)) for i, d in enumerate(docs)]
    return sorted(scored, key=lambda x: -x[1])[:top_k]


def classify(text: str, label_descriptions: dict[str, str]) -> tuple[str, float]:
    """Zero-shot classification by reranking label descriptions against the text.

    Using the reranker as a classifier means one model handles both retrieval
    and intent detection, and new labels need no retraining.
    """
    labels = list(label_descriptions)
    ranked = rerank(text, [label_descriptions[l] for l in labels], top_k=len(labels))
    best_idx, best_score = ranked[0]
    return labels[best_idx], best_score


# ---------------------------------------------------------------- extract
def extract_entities(text: str, labels: list[str]) -> list[dict]:
    """GLiNER-style zero-shot NER: amounts, dates, people, shops, invoice numbers..."""
    client = _sie()
    if client:
        res = client.extract(settings.extract_model, _item(text), labels=labels)
        return [{"label": e["label"], "text": e["text"], "score": e["score"]}
                for e in res["entities"]]
    return _regex_entities(text, labels)


def extract_structured(text: str, schema: dict, model: str | None = None) -> dict:
    """Schema-guided extraction (e.g. invoice -> {invoice_no, gstin, amount, date})."""
    client = _sie()
    if client:
        res = client.extract(model or settings.extract_model, _item(text),
                             labels=list(schema.get("properties", {})),
                             output_schema=schema)
        return res.get("data") or {}
    return {}


def ocr(image_bytes: bytes, fmt: str = "png") -> str:
    """Photo / scan -> markdown text via an SIE OCR model. Empty string when offline."""
    client = _sie()
    if not client:
        return ""
    from sie_sdk.types import Item
    res = client.extract(settings.ocr_model, Item(images=[{"data": image_bytes, "format": fmt}]))
    ents = res.get("entities") or []
    return ents[0]["text"] if ents else ""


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
