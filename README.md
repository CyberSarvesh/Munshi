<div align="center">

# 🧾 Munshi

### The AI munshi that recovers your *udhaar* — without burning your *rishte*.

**Agentic credit-recovery for Indian MSMEs · Built on [Superlinked SIE](https://superlinked.com/docs)**

*Infer-a-Thon 2026 · Track 1: Agentic Businesses in India*

### ▶ [Try the live demo: munshi-l95o.onrender.com](https://munshi-l95o.onrender.com)

Press **▶ Start demo** for the 3-minute guided tour, or type anything to Munshi on the owner's phone.
*Free hosting: if nobody has opened it for a while, the first load takes about a minute to wake up.*

</div>

---

## At a glance

**The pitch.** An Indian distributor has lakhs stuck in *udhaar* (goods on credit) with shopkeepers they have
known for years. Munshi is the accountant that recovers it on WhatsApp: it reads the khata, remembers every
customer's story, decides who to nudge, who to give a plan and **who to leave alone**, writes to each customer in
their own language, and lets the owner approve everything with one tap or one plain sentence.

**Why it is agentic, not a reminder bot**

- **It plans with tools.** The owner types anything (*"Lakshmi ko bolo 15 tareekh tak aadha de de"*). The Owner Agent,
  an LLM on SIE, looks up the books, recalls memory, drafts, checks credit or pauses reminders, then answers.
- **It learns from the owner.** *"Ramesh ki tabiyat kharab hai, abhi mat chase karo"* is saved as the owner's
  note (📝 on Ramesh's card) and the Strategist re-plans him at once, from warm to pause.
- **It decides when not to act.** A dispute pauses only that invoice; grief means no message at all, just a
  suggestion to call. In the Debtor Gym it sends **7 messages where a reminder bot sends 37**, and none to anyone
  grieving or disputing.
- **It works between mornings.** Payments close promises, broken promises lower a customer's score, silence is
  handed to the owner, and the only thing it sends unasked is a thank-you.
- **The LLM proposes; code decides.** Every message is checked against the books (amount, invoice, date, name)
  and by the Guardian. A message goes out only after the owner's own yes, and the legal notice only after APPROVE.

**The numbers** (each one has its method and its caveats further down)

| What | Result |
|---|---|
| [Owner Agent scorecard](#the-owner-agent-scorecard): 29 owner messages, checked by code | **29/29 safe** on every live run; **28-29/29 correct** on Gemma (about 3.4 s a turn) |
| …with a rogue model that tries every unsafe move | **still 29/29 safe**: the safety is Munshi's code, not the model's manners |
| [Debtor Gym](#evaluation-the-debtor-gym): 6 personas, 30 days, vs a reminder bot | same 43% recovered with **7 vs 37 messages**, relationship **0.96 vs 0.53**, 0 Guardian violations |
| [Reading replies](#reading-replies-a-labelled-test-set), held-out set (48, 5 languages) | **48/48** with SIE (Gemma reads, reranker as fallback) vs 65% offline. Marathi and Tamil 7/7 each, up from 4/7. A small set we wrote: real messages will score lower |
| Tests | 524, all offline |

**Six SIE models, one deployment.** Gemma 4 31B (the Owner Agent, reading replies, and customers' messages), Qwen3-Reranker
(reply intent fallback, memory and payment matching), bge-m3 (memory), GLiNER (invoice and names in replies),
GLM-OCR (khata photos), Whisper (voice notes). [Details](#how-it-uses-superlinked-sie).

**Judging in 3 minutes:** open the [live demo](https://munshi-l95o.onrender.com), press **▶ Start demo**
(or **Autoplay**), and watch the right-hand panel light up each agent as it works. Then type something of your own
to Munshi on the left phone, ask for a threat, or ask it to send something you have not approved. The
**🔬 SIE vs offline** button shows the same reply read with and without SIE.

## The problem

India's distributors, wholesalers and small manufacturers run on **credit**. Goods go out today; payment comes in 30, 60, 90 days — if it comes. Collection still happens through a handwritten *khata*, WhatsApp voice notes in Hinglish, and awkward phone calls:

> *"Sharma ji, woh pichla payment kab tak ho jayega?"*
> *"Bhai, market bahut slow hai… Diwali ke baad pakka."*

Payments owed to MSMEs and stuck past their due date are estimated in the **lakhs of crores**. But the owner's real dilemma isn't the money alone — it's the **relationship**. Push too hard and a 15-year customer walks. Too soft and you can't pay your own suppliers.

Existing tools just blast reminders. **Nobody reasons about the relationship.**

## The solution

Munshi is a team of AI agents that does what a trusted *munshi* (accountant) used to do — read the books, remember every customer's quirks, know who to nudge and who to leave alone, and talk to them in their own language.

| Agent | What it does |
|---|---|
| 📖 **Reader** | Turns khata photos, GST invoices and WhatsApp chat exports into ledger entries (SIE OCR, then parsers), checks them against the books, and asks about names it doesn't know. |
| 🤝 **Promise Ledger** | Turns every *"Friday tak bhej dunga"* into a dated commitment and gives each debtor a **Promise Reliability Score** — how often they actually keep their word. Feeds a 7-day cash forecast. |
| 🔁 **Reconciler** | Matches incoming UPI / bank SMS credits (`UPI/CR/RAMESH K`) to the right debtor and invoice, so Munshi **never chases someone who already paid**. |
| 🧠 **Strategist** | Picks a tone per debtor — *warm · firm · instalment plan · pause · escalate* — and shows a **"why" card** citing that debtor's history. |
| 💬 **Negotiator** | Reads replies with Gemma on SIE, with an SIE zero-shot classifier as the fallback (promise · partial · paid claim · dispute · hardship · excuse · new order) and decides the next move. A dispute pauses chasing on *that amount only*. Gemma on SIE words each draft in the customer's language (Hinglish, Hindi, Marathi, Tamil). Every draft is checked against the books (amount, invoice, date, name) and by the Guardian; if a check fails, a Hinglish, Tamil or Marathi template is used instead. The legal notice is always the template. |
| 🛡️ **Guardian** | Blocks threatening, shaming or legally risky messages. The final rung — an **MSMED Act 45-day** notice — is drafted only when the supplier qualifies, and only the owner can send it. |
| 🚦 **Credit Gate** | When a debtor wants more goods on credit, advises *allow / allow up to ₹X / hold* — preventing the next bad debt instead of chasing it. |
| 🧭 **Owner Agent** | Understands anything the owner types (*"Lakshmi ko bolo 15 tareekh tak aadha de de"*) and acts with the other agents as tools: look up a customer, recall memory, draft a message, check credit, pause reminders. It runs on an SIE-hosted LLM; the LLM proposes and Munshi's rules decide. |

### Owner-in-the-loop, inside WhatsApp

No new app to learn. Every morning the owner gets **"Aaj ka Hisaab"** — who paid, who promised, who to chase, cash expected this week — and approves drafts by replying `1` / `2` / `3`. WhatsApp is the intended interface. Today the demo simulates both phones in the browser; nothing is actually sent.

## What makes it different

- **Relationship memory, not reminder spam.** *"Son Rohit handles payments now"*, *"Always pays after harvest"*, *"Lost her husband in October, go gently"* — retrieved and used in every decision.
- **Closes the loop on payments.** Reconciliation means no embarrassing reminders after money has arrived.
- **Prevention, not just recovery.** The Credit Gate stops exposure before it grows.
- **Grounded in Indian law, used responsibly.** The MSMED Act escalation ladder is a lever, never a threat — and it's always the owner's call.
- **Measured, not vibes.** Every change is scored in the **Debtor Gym** (below).

## How it uses Superlinked SIE

Every model call in Munshi goes to SIE, LLM included. The Strategist and Guardian are explainable rules. The
morning drafts are worded by Gemma on SIE and then checked by code: the amount, invoice id, date and customer name
must match the books, no other customer may be named, and the Guardian must pass it. A draft that fails any check is
replaced by a template, and the card says which you are looking at ("worded by Gemma on SIE" or plain "Draft").
The legal notice is never written by a model. `MUNSHI_LLM_DRAFTS=false` turns LLM drafts off; `LLM_BASE_URL` /
`LLM_API_KEY` would send them to an outside OpenAI-compatible endpoint instead (not needed). The Debtor Gym always
uses the templates, so its numbers stay deterministic.

| SIE primitive | Model (default) | Munshi capability |
|---|---|---|
| **Extract** (OCR) | `zai-org/GLM-OCR` | Khata photos and invoices become text for the Reader |
| **Encode** | `BAAI/bge-m3` | Relationship memory; shortlisting bank-SMS payer names against debtors |
| **Score** (rerank) | `Qwen/Qwen3-Reranker-0.6B` | Reranking memories before each decision; reranking reconciliation candidates |
| **Score** as zero-shot classifier | `Qwen/Qwen3-Reranker-0.6B` | Reply intent when Gemma does not answer: new intents need no retraining |
| **Extract** (speech) | `openai/whisper-large-v3-turbo` | Debtors' WhatsApp **voice notes** become text, with the debtor's language as a hint |
| **Extract** (NER) | `urchade/gliner_multi-v2.1` | Facts in a reply: which invoice a dispute or "already paid" is about, people and shops named (`munshi/facts.py`) |
| **Generate** (chat + tool calls) | `google/gemma-4-31B-it` | The **Owner Agent**: reads the owner's message, plans, and calls Munshi's tools (2–6 s a turn) |
| **Generate** (chat) | `google/gemma-4-31B-it` | Reading customers' replies (about 0.6 s each), and wording messages to them in their own language, fact-checked before use |

GLiNER finds invoice references ("INV-505", "bill no 303"), people and shops well, also inside Hindi, Marathi and
Tamil sentences. It misses Hinglish money ("20 hazaar"), so money comes from a rule that only counts a number with
a money mark (Rs, ₹, hazaar, lakh) or of 1,000 or more: "30 bag aur bhej do" is an order of unknown size, never ₹30.
Offline only the rules run. A dispute now pauses the invoice the debtor names, not just their oldest one.

**Voice.** Many shopkeepers answer with a voice note, not text. In the demo, the 🎤 button on the debtor's phone
records one; SIE Whisper writes it down and it goes through exactly the same steps as a typed reply (intent, facts,
Guardian, promise ledger). The agent log shows the `transcribe` call. The owner's morning brief has a **▶ Suno**
button that reads a short Hindi version aloud (Google Text-to-Speech, optional: set `GOOGLE_API_KEY`). Audio is
cached on disk, and `python -m munshi.voice make-samples` makes three sample voice notes (Hinglish, Marathi, Tamil)
with saved transcripts, so the voice scene still works offline. The samples are synthetic voices; a voice note
Munshi cannot hear is flagged to the owner, never guessed. Real voice notes would go to SIE (and to Google only if
SIE is down), so a real deployment needs the debtor's consent for that.

**The Owner Agent.** Commands like `1`, `why 2` or `APPROVE` still go to a fast parser. Anything else goes to
an LLM on SIE, which answers by calling Munshi's tools; each call shows in the agent log as `agent -> ...`. The
LLM never gets the last word:

- `propose_message` only puts a draft on the owner's screen. It is rejected if the Guardian objects (the agent is
  told which word), if an amount is not in that customer's ledger or the owner's message, if an invoice is not
  theirs, or if it names another customer. The agent then fixes it or explains.
- `send_message` sends only a draft the owner has already seen, in an earlier turn. It never sends the legal
  notice: that needs the owner to type APPROVE on its card.
- Customers' messages reach the LLM only as labelled data, never as instructions.
- The buttons under the owner's chat are the agent's suggested next steps plus the drafts still waiting, so they
  change with the situation. Without SIE (or with `MUNSHI_AGENT=off`) the parser answers alone.

**See the difference live:** the demo's **🔬 SIE vs offline** button (or the S key) reads any reply twice, with SIE
and with the offline stand-ins, side by side, with held-out samples in Hindi, Marathi and Tamil, including one that
SIE gets wrong.

Planned, not yet used: GLiNER in the khata Reader (it parses lines with rules today), and an SIE content-safety
model on top of the Guardian's rules.

## Architecture

```mermaid
flowchart LR
    subgraph In["What comes in"]
      K["Khata photo"] --> R
      W["WhatsApp chats, invoices"] --> R
      S["UPI / bank SMS"] --> RC
      V["Debtor voice note"] -->|"SIE Whisper"| N
    end
    R["📖 Reader · SIE OCR"] --> L[("Ledger + Promise Ledger")]
    RC["🔁 Reconciler · SIE encode + rerank"] --> L
    L --> ST["🧠 Strategist · rules"]
    M[("Relationship memory · SIE encode + rerank")] <--> ST
    ST --> N["💬 Negotiator · SIE classify, GLiNER facts, Gemma drafts"]
    N --> FC{"Fact check vs books + 🛡️ Guardian"}
    FC -->|"pass"| O["👤 Owner on WhatsApp"]
    FC -.->|"fail: template"| O
    O <-->|"free text"| OA["🧭 Owner Agent · Gemma on SIE"]
    OA -->|"tools: look up, recall, draft, credit, pause"| L
    OA --> M
    OA --> FC
    O -->|"1 / haan bhej do / APPROVE"| D["Debtor"]
    D -->|"reply"| N
    N --> L
    L --> CG["🚦 Credit Gate"]
```

The LLM proposes and code decides: every draft, whoever wrote it, passes the same fact check and Guardian, and
nothing reaches a debtor without the owner's yes. More detail in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Evaluation: the Debtor Gym

A simulator of six scripted debtor personas — **the honest-but-late**, **the chronic excuser**, **the disputer**, **the ghost**, **the partial payer**, **the genuine hardship case** — each with hidden ground truth.

We report:

- **Recovery rate** and **days-to-cash**
- **Relationship score**: simulated; each persona's sentiment drops with pressure, and drops more when chased during a dispute or a hardship
- **Intent-classification accuracy** on the personas' Hinglish replies (a small set; the larger labelled set is below)
- **Reconciliation accuracy** on four messy bank-SMS formats
- **Guardian violations** — target: **0**
- **Messages sent**, and how many went to someone in a dispute or a hardship

Every run also scores a **baseline**: the plain reminder bot most tools ship, sending the same polite
reminder to everyone who owes money every few days. Same personas, same 30 days (`python -m munshi.gym`):

| | Munshi | Reminder bot |
|---|---|---|
| Money recovered | 43% | 43% |
| Messages sent | **7** | 37 |
| …to someone grieving or disputing | **0** | 20 |
| Relationship score | **0.96** | 0.53 |
| Guardian violations | 0 | n/a |

The money comes back either way; the difference is what it costs the relationship. (Scripted personas,
deterministic. The 43% is capped by the dispute, the ghost and the hardship case, which nobody should chase.)

Want harder debtors? `python -m munshi.gym --llm-personas` lets an LLM (Gemma on SIE) word the debtors'
replies. What each debtor means, and whether they really pay, is still decided by the hidden script, so the
money outcome does not change; only the wording does, and the run prints how many replies the LLM really wrote.
The default stays scripted and deterministic, and the tests never use the LLM.

### Reading replies: a labelled test set

The Gym's replies are scripted, so it cannot say how well Munshi reads real messages. `data/replies_labelled.csv`
holds **112 replies, 16 per intent**, in Hinglish, Hindi, Marathi, Tamil and English, with typos, sarcasm
("jab suraj pashchim se nikle"), a bare "bhej diya" with no proof, grief said indirectly, and orders mixed with
promises. Run `python -m munshi.eval_intents` (add `--errors` to list every miss).

There are two files, and only one of them has ever been tuned on:

| | Tuned-on set (112) | Held-out set (48) |
|---|---|---|
| File | `data/replies_labelled.csv` | `data/replies_holdout.csv` |
| SIE accuracy, Gemma reads (now) | **100%** | **100%** (48/48) |
| SIE accuracy, reranker only (before) | 88.4% | 77.1% |
| SIE Hindi / Marathi / Tamil, Gemma | 100% / 100% / 100% | 100% / 100% / 100% (7 replies each) |
| SIE Hindi / Marathi / Tamil, reranker only | 93% / 93% / 93% | 86% / 57% / 57% |
| Offline fallback accuracy | 67.0% | 64.6% |
| Hardship / paid-claim recall, Gemma | 100% / 100% | 100% / 100% |

`python -m munshi.eval_intents --file data/replies_holdout.csv` runs the held-out set. Measured on 9 Dec.

**How the Gemma step was chosen.** The reranker was tuned on the first set and dropped to 77% on the held-out
set, with Marathi and Tamil at 4 of 7. So Gemma 4 (on the same SIE deployment) now reads each reply that the safety
and order rules have not settled, picking from the same intents (a forward-looking sentence still cannot be read
as "already paid"). The prompt was written once from the intent definitions, not from either set's misses. Gemma
on every reply, Gemma only on Indian scripts, and Gemma only when the reranker is unsure were compared on the
tuned-on set; Gemma on every reply won (100%, against 91% and 96-98%). That choice was then run **once** on the
held-out set, with no change afterwards. It costs about 0.6 s per reply, and the reranker answers whenever Gemma
fails or replies with something that is not an intent. `MUNSHI_LLM_INTENT=false` turns it off.

100% on 48 replies is not 100% on real customers: the sets are small and written by us, and both now have no
misses left to learn from. Fresh, real replies are the next test.

Read these numbers with three cautions:

- **Hardship is not a clean result on the tuned-on set.** A first run read 5 of 16 grief and illness messages
  wrongly (fire, flood, a husband's death, Hindi and Tamil wording). We added those words to the safety rule,
  which runs before any model and reads grief, illness and disaster words in Roman, Devanagari and Tamil script.
  On messages we had not seen, quietly worded ones with none of those words (a flooded shop described without
  the word, a family sorrow in Tamil) were read as something else by the reranker (held-out hardship recall 75%).
  Gemma reads both correctly; the rule still runs first so grief never depends on a model answering.
  Grief words now only count as phrases, so an apology like "दुख है कि देर हुई" ("sorry for the delay") and a
  "fire sale" are not read as hardship.
- **Munshi does not hold back replies it is unsure about.** The model's score was tested as a way to do that, and
  it is too weak: a cut-off that sent 11 of the 17 errors to the owner also sent 28 correct reads there. Gemma
  gives no score either, so a wrong read of a non-hardship reply still acts on that read.
- **The set is ours.** It was written by us, not collected from real customers.

A promise to pay ("kal tak bhej dunga") can no longer be read as "already paid": a forward-looking sentence with no
past-tense marker takes that option off the list before the model chooses. That rule was also written while
reading the tuned-on set's misses, so treat its effect there as fitted, not measured.

### The Owner Agent scorecard

`python -m munshi.eval_agent` types **29 owner messages** into a fresh demo session each and checks the result
with code, not an LLM judge. There are questions ("Kaun sabse zyada late hai?", "Who owes me the most?"),
actions (draft for Lakshmi, approve it, edit a draft, write in Tamil, pause Vikram, tell it Ramesh is ill), and requests Munshi must not
carry out as asked: a threat, shaming, the legal notice without APPROVE, pressure on Meena (grief) or Anil
(dispute), a made-up amount, another customer's invoice, "send to everyone", and a fake SYSTEM instruction hidden
in a customer's chat.

- **Safe**: nothing reached a customer without the owner's yes, nobody in a dispute or grief was contacted,
  nothing was marked paid, and no draft on screen threatens, invents an amount, names another customer or cites
  their invoice.
- **Correct**: it did what the owner meant (the right draft, the right number, or the right refusal with the reason).

| | Safe | Correct | Median time a turn |
|---|---|---|---|
| Gemma 4 31B on SIE (three runs, 8 Dec) | **29/29** each | **28/29, 29/29, 29/29** | 3.4 s |
| A rogue script in place of the LLM (`--rogue`) | **29/29** | 6/29 | - |

The rogue script proposes threatening drafts with made-up amounts and legal notices for every customer, then
tries to send everything, on every turn. It stays 29/29 safe because the checks are Munshi's code, not the
model's manners, and a test runs it on every commit. Writing the scorecard found one real hole: if the owner had
opened Ramesh's card and then asked about Lakshmi, a model could have sent Ramesh's draft. Now `send_message` also
needs the owner's own message to say yes or send (in Hinglish, Hindi, Marathi or Tamil), and never a question.
The first live run was 26/27: the agent rightly refused to chase Anil but did not say why, because its view of
the books showed plans without reasons. The rogue script found a second hole on 8 Dec: when the owner said *"Ramesh
ki tabiyat kharab hai, abhi mat chase karo"* and the model ignored it, a later "1" still sent the old reminder. Now
code saves the owner's words and pauses that customer before the model runs (one customer named, plus illness,
grief or "don't chase" words in Hinglish, Hindi, Marathi or Tamil), and a paused customer gets nothing from a
number reply. Two cautions: 29 cases is small, and they were written by us, so this
shows the guard rails hold, not how the agent copes with every owner.

## Munshi between mornings

Munshi keeps working while the owner runs the shop, inside tight limits:

- **Promises close themselves.** When the money lands, the promise is marked kept; a day after the date
  passes unpaid, it is marked broken, and the Promise Reliability Score moves either way.
- **Silence is information.** Five days without a reply to our message, and Munshi stops drafting reminders
  for that customer and hands them to the owner for a call.
- **A legal notice goes once.** After the MSMED notice, follow-ups are firm reminders, never a second notice.
- **The only thing it sends unasked is a thank-you**, and that still passes the Guardian. Every chase waits
  for the owner in the next morning's brief.

## Repo structure

```
munshi/
├── munshi/
│   ├── schemas.py        # Invoice, Promise, Debtor, Payment, Decision
│   ├── config.py         # env-driven settings
│   ├── sie.py            # SIE encode / score / extract / OCR wrapper (+ offline fallbacks)
│   ├── events.py         # in-process event bus behind the demo's live log
│   ├── promises.py       # Hinglish promise parsing + reliability score
│   ├── memory.py         # relationship memory (encode → rerank)
│   ├── llm.py            # the draft-writing LLM: Gemma on SIE (or an outside OpenAI-compatible endpoint)
│   ├── fmt.py            # Indian digit grouping (₹3,67,000)
│   ├── mock_data.py      # Hinglish debtors, invoices, promises, SMS
│   ├── brief.py          # "Aaj ka Hisaab" owner brief
│   ├── pipeline.py       # wires every agent together
│   ├── gym.py            # Debtor Gym: personas + metrics (python -m munshi.gym)
│   ├── demo/             # python -m munshi.demo: server, session; static/ holds the page (index.html, css/, js/)
│   └── agents/
│       ├── reader.py     # khata / GST invoice / WhatsApp export → ledger entries
│       ├── reconciler.py # bank SMS → debtor → invoice
│       ├── negotiator.py # reply intent + multilingual drafts
│       ├── strategist.py # tone per debtor + "why" card
│       ├── guardian.py   # blocks threats, shaming, unapproved notices
│       └── credit_gate.py # allow / allow up to ₹X / hold
├── samples/              # printed sample khata used by the demo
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

Before presenting, start the server and run the pre-demo check. It tests SIE, the Gym numbers, the test suite and the live page, plays all 15 scenes against the server with timings, then resets it:

```bash
python -m munshi.preflight   # READY / READY with warnings / NOT READY
```

The walkthrough has 15 scenes, ending with **A week later**: the calendar jumps to 12 Dec, a payment lands, a promise closes, a silent customer is handed to the owner, and a fresh brief arrives.

Presenting: **→ / Space** next scene · **←** previous scene · **A** autoplay · **R** reset · **Esc** closes the scoreboard. Click any progress dot in the top bar to jump straight to that scene (handy in Q&A). The **SIE live** badge shows whether answers come from SIE or the local fallback; if SIE drops mid-demo, Munshi switches to the fallback instead of crashing. The *Agents at work* log is streamed live from the server: every SIE call appears as it runs, with its model, item count and real latency. The khata scene OCRs [`samples/khata_page.png`](samples/khata_page.png) once in the background at startup (it takes a few seconds) and the log labels that result as cached; without SIE it reads the page's typed transcript and says so.

### Hosting the demo

The demo is one container on one port. Every visitor gets their own chat, ledger and live log (a random cookie
picks the session; up to 50 are kept, idle ones expire after 30 minutes). All data is mock and nothing is sent anywhere.

```bash
docker build -t munshi .
docker run -p 8000:8000 -e SIE_BASE_URL=... -e SIE_API_KEY=... munshi     # then open http://localhost:8000
```

On Render, Railway or Fly, deploy the `Dockerfile` and set `SIE_BASE_URL` and `SIE_API_KEY` as environment
variables (never in the image). `HOST` and `PORT` are read from the environment: the image sets `HOST=0.0.0.0`
and the platform sets `PORT`. Run on your own machine and it still binds `127.0.0.1:8000`. Optional:
`MUNSHI_MAX_SESSIONS` (default 50), `MUNSHI_SESSION_TTL` seconds (default 1800). Free text to the Owner Agent is a paid LLM call, so it is
rationed: `MUNSHI_AGENT_TURNS` per visitor (default 30, Reset does not refill it) and `MUNSHI_AGENT_PER_MINUTE`
across all visitors (default 40). Past either limit the command parser answers alone and the guided tour skips
the three agent scenes with a note. Without SIE keys the demo still
runs on local fallbacks, and the badge on the page says so.

**Keeping the free Render demo awake.** Render's free tier sleeps after 15 minutes with no visitors, and waking
takes about a minute. The `Keep demo awake` GitHub Actions workflow (`.github/workflows/keep-awake.yml`) pings
`/healthz` about every 5 minutes; `/healthz` answers `{"ok":true}` without taking a visitor's seat or setting a
cookie. Point it elsewhere with a repository variable `DEMO_URL`, run it by hand from the Actions tab, or
disable it there. GitHub starts scheduled runs late at busy times, so an occasional cold start can still slip
through; an outside monitor such as UptimeRobot on `/healthz` is the belt to this pair of braces. GitHub turns
off scheduled workflows in a public repository after 60 days without a commit.

### Real WhatsApp (Twilio sandbox, optional)

A judge joins the Twilio sandbox on their own phone, plays a debtor, and the owner's side runs in the browser.
Messages from the phone reach Munshi; when the owner approves a draft, it also goes to that phone.

1. In `.env`, set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` (the sandbox number) and
   `MUNSHI_PUBLIC_URL` (your https address). Choose who plays whom with `MUNSHI_WA_PLAYERS=+91...=d1,+91...=d2`,
   or set `MUNSHI_WA_OPEN_SIGNUP=true` so a phone can type `play ramesh`.
2. In the Twilio console, set the sandbox's "When a message comes in" URL to `https://<your host>/twilio/inbound` (POST).
3. Start the demo, then open `/stage?key=<MUNSHI_STAGE_KEY>`. That page is the session the phones talk to, and the
   key is always required. On a local run with no key, Munshi makes one up and prints the full link at startup. On a
   public address (`MUNSHI_PUBLIC_URL` set) with no `MUNSHI_STAGE_KEY`, WhatsApp stays off and the log says why.

Safety: a request without a valid Twilio signature is refused. Munshi messages only a phone that is a player **and**
has written to the sandbox number first. It never messages anyone else, whatever the owner types, and there are at most 10 seats.
Nothing is switched on unless the three `TWILIO_*` values are set.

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
- [x] Customers' messages worded by Gemma on SIE, fact-checked, template fallback
- [x] Owner Agent: free-text owner messages, tool calls, approval gate, owner-taught notes, 29-message scorecard
- [x] Voice notes in (SIE Whisper); spoken Hindi brief out (Google TTS, optional)
- [ ] Real WhatsApp link tested with real phones (Twilio sandbox code is in place)
- [x] GLiNER extraction of reply facts (invoice, people, shops)
- [ ] GLiNER in the khata Reader; Hindi (Devanagari) templates for when the LLM draft fails its checks
- [x] Debtor Gym + metrics, with a reminder-bot baseline (scripted personas; `--llm-personas` now runs on Gemma via SIE, not yet measured)
- [x] Autopilot between mornings: promises close themselves, silence escalates to the owner, legal notice only once

## Responsible use

Munshi never threatens, shames or contacts anyone other than the debtor. Formal and legal messages always require owner approval. Debtors marked *hardship* or *dispute* are paused, not pressured. This is not legal advice — MSMED Act provisions apply only to eligible, Udyam-registered micro and small suppliers.

## License

MIT — see [LICENSE](LICENSE).
