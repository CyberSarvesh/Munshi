# Munshi — Architecture

## Design principles

1. **The owner stays in charge.** Munshi drafts and recommends; the owner approves anything that leaves the shop.
2. **Models perceive and propose; rules decide.** SIE handles OCR, speech, retrieval, reranking, classification and fact extraction. The Strategist and Guardian are rules, so every decision can be explained. Gemma on SIE words customers' messages and runs the Owner Agent, but whatever it writes passes the same fact check (the books) and the Guardian, and nothing is sent without the owner's yes.
3. **Every decision is explainable.** Each action carries a "why" card with the evidence it used.
4. **Relationships are an asset.** The objective is cash recovered *and* relationship preserved.

## The decision loop (per debtor, daily)

```
1. Refresh   — Reconciler applies new UPI/bank credits; Promise Ledger closes due promises (kept / broken)
2. Recall    — Memory retrieves top notes for "how should we approach this debtor now?" (encode → rerank)
3. Decide    — Strategist picks a tone from: outstanding, days overdue, Promise Reliability Score,
               open disputes, hardship signs, silence since our last message, relationship notes
4. Draft     — Gemma on SIE words the message in the debtor's language; it must match the books (amount,
               invoice id, date, name) and name no one else, or the template is used (Hinglish, Tamil, Marathi).
               The legal notice is always the template.
5. Guard     — Guardian checks the draft against its rules; blocked drafts go to the owner
6. Approve   — Owner gets it in "Aaj ka Hisaab" and replies 1 (send) / 2 (edit) / 3 (skip)
7. Listen    — Debtor's reply (typed, or a voice note via SIE Whisper) → intent classification + GLiNER facts
               (which invoice, who) → promise capture / dispute pause on that invoice / escalation
```

## The Owner Agent (`demo/owner_agent.py`)

Anything the owner types that is not a fixed command (`1`, `why 2`, `APPROVE`...) goes to Gemma on SIE with
Munshi's tools: `list_debtors`, `debtor_details`, `recall_memory`, `show_card`, `propose_message`, `send_message`,
`check_credit`, `pause_reminders`, `remember`, `suggest_replies`. At most 6 tool steps a turn. The rules around it:

- `propose_message` only puts a draft on screen, after the Guardian and the ledger check; a rejection tells the
  model exactly what failed (which word, which amount is allowed) so it can fix it.
- `send_message` needs a draft the owner saw in an earlier turn **and** the owner's own words saying yes or send
  (Hinglish, Hindi, Marathi, Tamil), never a question. The legal notice needs APPROVE on its card.
- Customers' messages reach the model only as labelled data.
- `remember` saves a fact the owner tells it ("Owner, 08 Dec: ...", 📝 on the card) and re-plans that customer at
  once through `Pipeline.decide_one` (Strategist, Negotiator, Guardian). It is refused unless the owner's own message
  names that customer or their card is on screen, so a customer's words can never become a fact.
- Code does not wait for the model: if the owner names one customer with illness, grief or "don't chase" words,
  the session saves the note and pauses or re-plans before the model runs. A paused customer gets nothing from `1`.
- In the public demo it is rationed (30 turns a visitor, 40 a minute overall); past that the parser answers.

`python -m munshi.eval_agent` scores it on 29 owner messages, and `--rogue` replaces the model with a script
that tries every unsafe call, to show the safety does not depend on the model.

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

Threat words are first-person forms ("dekh lunga", "baghun gheen"), so polite phrases like "baaki baad mein dekh lenge"
(we'll sort the rest out later) are not blocked.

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
| Entity extraction: invoice, people, shops in replies | `urchade/gliner_multi-v2.1` |
| Speech to text: debtors' voice notes | `openai/whisper-large-v3-turbo` |
| LLM: Owner Agent (tool calls) and customers' messages | `google/gemma-4-31B-it` |
