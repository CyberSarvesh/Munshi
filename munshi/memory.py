"""Relationship memory: everything Munshi knows about a debtor, retrievable by meaning.

Stores free-text notes ("Son Rohit handles payments now", "Pays after harvest")
plus past messages, embeds them with SIE `encode`, and retrieves with
`encode` -> top-k -> SIE `score` rerank. In production swap the in-memory list
for LanceDB / Qdrant / pgvector.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import sie


@dataclass
class MemoryItem:
    debtor_id: str
    text: str
    kind: str = "note"          # note | message | event
    vector: list[float] = field(default_factory=list, repr=False)


class RelationshipMemory:
    def __init__(self) -> None:
        self.items: list[MemoryItem] = []

    def add(self, debtor_id: str, text: str, kind: str = "note") -> None:
        vec = sie.embed([text])[0]
        self.items.append(MemoryItem(debtor_id, text, kind, vec))

    def add_many(self, entries: list[tuple[str, str, str]]) -> None:
        """Bulk add (debtor_id, text, kind) with one encode call instead of one per note."""
        if not entries:
            return
        vecs = sie.embed([t for _, t, _ in entries])
        self.items += [MemoryItem(d, t, k, v) for (d, t, k), v in zip(entries, vecs)]

    def recall(self, debtor_id: str, query: str, k: int = 4) -> list[str]:
        pool = [m for m in self.items if m.debtor_id == debtor_id]
        if not pool:
            return []
        qv = sie.embed([query])[0]
        candidates = sorted(pool, key=lambda m: -sie.cosine(qv, m.vector))[: k * 3]
        ranked = sie.rerank(query, [c.text for c in candidates], top_k=k)
        return [candidates[i].text for i, _ in ranked]
