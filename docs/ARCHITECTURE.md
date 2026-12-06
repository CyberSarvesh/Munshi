# Munshi — Architecture

## Design principles

1. **The owner stays in charge.** Munshi drafts and recommends; the owner approves anything that leaves the shop.
2. **Small models for perception, explainable rules for judgement.** SIE handles OCR, retrieval, reranking and classification. The Strategist and Guardian are rules, so every decision can be explained. An LLM may write drafts (optional hook, untested), but every draft still passes the Guardian.
3. **Every decision is explainable.** Each action carries a "why" card with the evidence it used.
4. **Relationships are an asset.** The objective is cash recovered *and* relationship preserved.

## The decision loop (per debtor, daily)

```
1. Refresh   — Reconciler applies new UPI/bank credits; Promise Ledger closes due promises (kept / broken)
2. Recall    — Memory retrieves top notes for "how should we approach this debtor now?" (encode → rerank)
3. Decide    — Strategist picks a tone from: outstanding, days overdue, Promise Reliability Score,
               open disputes, hardship signs, silence since our last message, relationship notes
4. Draft     — Negotiator fills a template (Hinglish; Tamil for Tamil speakers)
5. Guard     — Guardian checks the draft against its rules; blocked drafts go to the owner
6. Approve   — Owner gets it in "Aaj ka Hisaab" and replies 1 (send) / 2 (edit) / 3 (skip)
7. Listen    — Debtor's reply → intent classification → promise capture / dispute pause / escalation
```

## Strategist policy (as implemented in `agents/strategist.py`, first match wins)

| # | Situation | Tone |
|---|---|---|
| 1 | Nothing outstanding | No message |
| 2 | Open dispute on an invoice | **Pause** that amount; owner resolves the claim |
| 3 | No reply 5+ days after our message, or notes say they stopped responding | **Escalate** to the owner (a call, not another reminder) |
| 4 | Hardship signs in notes or memory | **Pause**; owner calls personally |
| 5 | Promise score < 0.4, 45+ days overdue, ₹25,000+, supplier is an eligible MSE | **Formal** MSMED-aware notice, owner approval mandatory, sent once; afterwards **Firm** |
| 6 | Notes say they pay in parts | **Plan** (instalments) |
| 7 | Promise score ≥ 0.6, or 10+ years and ≥ 0.5 | **Warm** |
| 8 | Anything else | **Firm**, with a specific date |

Every rule writes its evidence into the "why" card. The Debtor Gym scores any change to this table.

## Guardian rules

Today (`agents/guardian.py`):
- Blocks threats, insults, public shaming, fake legal threats, and mentions of police / goons / "consequences"
- Blocks bringing in third parties (family, neighbours, employer)
- Formal notices only if `MUNSHI_UDYAM_MSE=true`, and always owner-approved
- Never sends to a debtor marked pause

Planned:
- Quiet hours (no messages before 9 am or after 8 pm) and the debtor's festival days
- An SIE content-safety model on every draft, on top of the rules

## Data model

See `munshi/schemas.py`: `Debtor`, `Invoice`, `Promise`, `Payment`, `Decision`, plus enums `Intent` and `Tone`.

## SIE models (defaults, all swappable via `.env`)

| Role | Default model |
|---|---|
| Embeddings | `BAAI/bge-m3` (multilingual) |
| Reranker / zero-shot classifier | `Qwen/Qwen3-Reranker-0.6B` |
| OCR | `zai-org/GLM-OCR` |
| Entity extraction (wrapped, not yet used by an agent) | `urchade/gliner_multi-v2.1` |
