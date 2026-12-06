<div align="center">

# 🧾 Munshi

### The AI munshi that recovers your *udhaar* — without burning your *rishte*.

**Agentic credit-recovery for Indian MSMEs · Built on [Superlinked SIE](https://superlinked.com/docs)**

*Infer-a-Thon 2026 · Track 1: Agentic Businesses in India*

</div>

---

## The problem

India's distributors, wholesalers and small manufacturers run on **credit**. Goods go out today; payment comes in 30, 60, 90 days — if it comes. Collection still happens through a handwritten *khata*, WhatsApp voice notes in Hinglish, and awkward phone calls:

> *"Sharma ji, woh pichla payment kab tak ho jayega?"*
> *"Bhai, market bahut slow hai… Diwali ke baad pakka."*

Delayed payments to MSMEs run into **lakhs of crores** every year. But the owner's real dilemma isn't the money alone — it's the **relationship**. Push too hard and a 15-year customer walks. Too soft and you can't pay your own suppliers.

Existing tools just blast reminders. **Nobody reasons about the relationship.**

## The solution

Munshi is a team of AI agents that does what a trusted *munshi* (accountant) used to do — read the books, remember every customer's quirks, know who to nudge and who to leave alone, and talk to them in their own language.

| Agent | What it does |
|---|---|
| 📖 **Reader** | Turns khata photos, GST invoices and WhatsApp chat exports into a clean ledger (OCR + zero-shot extraction). |
| 🤝 **Promise Ledger** | Turns every *"Friday tak bhej dunga"* into a dated commitment and gives each debtor a **Promise Reliability Score** — how often they actually keep their word. Feeds a 7-day cash forecast. |
| 🔁 **Reconciler** | Matches incoming UPI / bank SMS credits (`UPI/CR/RAMESH K`) to the right debtor and invoice, so Munshi **never chases someone who already paid**. |
| 🧠 **Strategist** | Picks a tone per debtor — *warm · firm · instalment plan · pause · escalate* — and shows a **"why" card** citing that debtor's history. |
| 💬 **Negotiator** | Talks in the debtor's language (Hindi, Hinglish, Marathi, Tamil…), classifies replies (promise · partial · dispute · hardship · excuse · new order) and decides the next move. A dispute pauses chasing on *that amount only*. |
| 🛡️ **Guardian** | Blocks threatening, shaming or legally risky messages. The final rung — an **MSMED Act 45-day** notice — is drafted only when the supplier qualifies, and only the owner can send it. |
| 🚦 **Credit Gate** | When a debtor wants more goods on credit, advises *allow / allow up to ₹X / hold* — preventing the next bad debt instead of chasing it. |

### Owner-in-the-loop, inside WhatsApp

No new app to learn. Every morning the owner gets **"Aaj ka Hisaab"** — who paid, who promised, who to chase, cash expected this week — and approves drafts by replying `1` / `2` / `3`. A web dashboard exists for the demo, but WhatsApp is the real interface.

## What makes it different

- **Relationship memory, not reminder spam.** *"Son Rohit handles payments now"*, *"Always pays after harvest"*, *"Lost his father in March — go gently"* — retrieved and used in every decision.
- **Closes the loop on payments.** Reconciliation means no embarrassing reminders after money has arrived.
- **Prevention, not just recovery.** The Credit Gate stops exposure before it grows.
- **Grounded in Indian law, used responsibly.** The MSMED Act escalation ladder is a lever, never a threat — and it's always the owner's call.
- **Measured, not vibes.** Every change is scored in the **Debtor Gym** (below).

## How it uses Superlinked SIE

SIE runs every small-model task; a frontier LLM only does planning and negotiation.

| SIE primitive | Munshi capability |
|---|---|
| **Extract** (OCR / doc → markdown) | Reading khata photos and invoices |
| **Extract** (GLiNER zero-shot NER + JSON schema) | Amounts, dates, parties, GSTINs, invoice numbers from messy Hinglish text |
| **Encode** | Relationship memory; candidate matching of bank-SMS payer names to debtors |
| **Score** (rerank) | Reranking memories before each decision; reranking reconciliation candidates |
| **Score** as zero-shot classifier | Reply intent detection — new intents need no retraining |
| **Extract** (OCR, GLM-OCR) | Khata photos and invoices become text for the Reader |
| Guardian (rule-based today) | Checks every outgoing draft. An SIE safety model is planned on top |

## Architecture

```mermaid
flowchart LR
    subgraph Inputs
      K[Khata photo] --> R
      I[GST invoices] --> R
      W[WhatsApp chats] --> R
      S[UPI / bank SMS] --> RC
    end
    R[📖 Reader] --> L[(Ledger + Promise Ledger)]
    RC[🔁 Reconciler] --> L
    L --> ST[🧠 Strategist]
    M[(Relationship memory)] <--> ST
    ST --> N[💬 Negotiator]
    N --> G[🛡️ Guardian]
    G -->|approved draft| O[👤 Owner on WhatsApp]
    O -->|1 / 2 / 3| D[Debtor]
    D -->|reply| N
    N --> L
    L --> CG[🚦 Credit Gate]
```

More detail in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Evaluation: the Debtor Gym

A simulator of LLM-played debtor personas — **the honest-but-late**, **the chronic excuser**, **the disputer**, **the ghost**, **the partial payer**, **the genuine hardship case** — each with hidden ground truth.

We report:

- **Recovery rate** and **days-to-cash**
- **Relationship score** (debtor sentiment across the conversation)
- **Intent-classification accuracy** on a labelled Hinglish reply set
- **Reconciliation accuracy** on messy bank SMS
- **Guardian violations** — target: **0**

## Repo structure

```
munshi/
├── munshi/
│   ├── schemas.py        # Invoice, Promise, Debtor, Payment, Decision
│   ├── config.py         # env-driven settings
│   ├── sie.py            # SIE encode / score / extract wrapper (+ offline fallbacks)
│   ├── promises.py       # Hinglish promise parsing + reliability score
│   ├── memory.py         # relationship memory (encode → rerank)
│   ├── llm.py            # planner / negotiator LLM (OpenAI-compatible)
│   ├── mock_data.py      # Hinglish debtors, invoices, promises, SMS
│   ├── brief.py          # "Aaj ka Hisaab" owner brief
│   ├── pipeline.py       # wires every agent together
│   ├── gym.py            # Debtor Gym: personas + metrics (python -m munshi.gym)
│   └── agents/
│       ├── reconciler.py # bank SMS → debtor → invoice
│       ├── negotiator.py # reply intent + multilingual drafts
│       ├── strategist.py # tone per debtor + "why" card
│       ├── guardian.py   # blocks threats, shaming, unapproved notices
│       └── credit_gate.py # allow / allow up to ₹X / hold
├── tests/
├── docs/ARCHITECTURE.md
├── requirements.txt
└── .env.example
```

## Getting started

```bash
git clone https://github.com/CyberSarvesh/munshi.git
cd munshi
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add your SIE + LLM keys

# Run SIE locally (CPU) — or use SIE serverless with an API key
docker run -p 8080:8080 ghcr.io/superlinked/sie-server:latest-cpu-default
```

Run the demo (chat UI, bank-SMS simulator and Debtor Gym scoreboard):

```bash
python -m munshi.demo        # then open http://127.0.0.1:8000
python -m pytest tests -q    # unit tests always run offline
```

Presenting: **→ / Space** next scene · **←** previous scene · **A** autoplay · **R** reset · **Esc** closes the scoreboard. Click any progress dot in the top bar to jump straight to that scene (handy in Q&A). The **SIE live** badge shows whether answers come from SIE or the local fallback; if SIE drops mid-demo, Munshi switches to the fallback instead of crashing. The *Agents at work* log is streamed live from the server: every SIE call appears as it runs, with its model, item count and real latency. The khata scene OCRs [`samples/khata_page.png`](samples/khata_page.png) once in the background at startup (it takes a few seconds) and the log labels that result as cached; without SIE it reads the page's typed transcript and says so.

Without SIE configured, Munshi falls back to lightweight local heuristics so you can explore the code — but the real thing runs on SIE.

## Status & roadmap

- [x] Problem research, agent design, evaluation plan
- [x] Core data model and SIE integration layer
- [x] Promise Ledger (Hinglish date parsing + reliability score)
- [x] Reconciler and Negotiator starters
- [x] Reader (OCR + parsers for khata, GST invoices, WhatsApp exports; tested on a printed sample, not yet on handwriting)
- [x] Strategist + Guardian + Credit Gate
- [x] Hinglish mock dataset (debtors, invoices, chats, bank SMS)
- [x] "Aaj ka Hisaab" brief and end-to-end pipeline
- [x] WhatsApp-style demo UI (`python -m munshi.demo`, then open http://127.0.0.1:8000). Mock data; nothing is really sent
- [ ] Real WhatsApp link (Twilio sandbox) and an LLM key for non-template drafts
- [x] Debtor Gym + metrics (scripted personas; LLM-played personas still to do)

## Responsible use

Munshi never threatens, shames or contacts anyone other than the debtor. Formal and legal messages always require owner approval. Debtors marked *hardship* or *dispute* are paused, not pressured. This is not legal advice — MSMED Act provisions apply only to eligible, Udyam-registered micro and small suppliers.

## License

MIT — see [LICENSE](LICENSE).
