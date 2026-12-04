# Munshi — Architecture

## Design principles

1. **The owner stays in charge.** Munshi drafts and recommends; the owner approves anything that leaves the shop.
2. **Small models for perception, a big model for judgement.** SIE handles extraction, retrieval, reranking, classification and safety. A frontier LLM handles strategy and negotiation.
3. **Every decision is explainable.** Each action carries a "why" card with the evidence it used.
4. **Relationships are an asset.** The objective is cash recovered *and* relationship preserved.

## The decision loop (per debtor, daily)

```
1. Refresh   — Reconciler applies new UPI/bank credits; Promise Ledger closes due promises (kept / broken)
2. Recall    — Memory retrieves top notes for "how should we approach this debtor now?" (encode → rerank)
3. Decide    — Strategist picks a tone from: outstanding, days overdue, Promise Reliability Score,
               open disputes, hardship flags, festival calendar, relationship notes
4. Draft     — Negotiator writes the message in the debtor's language
5. Guard     — Guardian checks policy + content safety; blocks or downgrades
6. Approve   — Owner gets it in "Aaj ka Hisaab" and replies 1 (send) / 2 (edit) / 3 (skip)
7. Listen    — Debtor's reply → intent classification → promise capture / dispute pause / escalation
```

## Strategist policy (starting point, tuned in the Debtor Gym)

| Situation | Tone |
|---|---|
| Open dispute on the invoice | **Pause** that amount; route to owner with invoice + challan |
| Hardship flag in memory | **Pause** / gentle check-in only |
| Festival day or debtor's quiet hours | **Wait** |
| Overdue < 15 days, PRS ≥ 0.7 | **Warm** |
| Broken promise, PRS 0.4–0.7 | **Firm**, with a specific date |
| Repeated excuses, large exposure | **Plan** (instalments) |
| > 45 days, supplier is an eligible MSE, owner opted in | **Formal** (MSMED-aware notice, owner approval mandatory) |
| Anything ambiguous or high-value | **Escalate** to owner |

## Guardian rules

- No threats, insults, public shaming, or mentions of police / goons / "consequences"
- No contacting third parties (family, neighbours, other suppliers)
- No messages before 9 am / after 8 pm, or on the debtor's marked festival days
- Formal / legal notices only if `udyam_registered_mse = true`, always owner-approved
- Content-safety model run on every draft; anything flagged is blocked, not sent

## Data model

See `munshi/schemas.py`: `Debtor`, `Invoice`, `Promise`, `Payment`, `Decision`, plus enums `Intent` and `Tone`.

## SIE models (defaults, all swappable via `.env`)

| Role | Default model |
|---|---|
| Embeddings | `BAAI/bge-m3` (multilingual) |
| Reranker / zero-shot classifier | `BAAI/bge-reranker-v2-m3` |
| Entity extraction | `urchade/gliner_multi-v2.1` |
| OCR | an SIE OCR model (e.g. LightOnOCR / GLM-OCR) |
