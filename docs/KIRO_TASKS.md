# Tasks for Kiro

Written 6 Dec 2026, from `main` at commit `9bd2b45`. Each task stands alone: pick one, finish it, merge, then the next.

## Ground rules (every task)

- Start from the latest `main` and pull first. The demo UI and session were rebuilt recently; an older copy will conflict.
- `python -m pytest tests -q` must pass, and it must stay **offline**. `tests/conftest.py` turns SIE off; new tests must not need a network or an API key.
- Don't edit `munshi/demo/static/index.html` or `munshi/demo/session.py` unless the task says so. They hold the scripted walkthrough, and small changes can break a scene.
- Never commit `.env` or `.claude/`.
- Done means:
  - the tests pass;
  - `python -m munshi.gym` still prints 0 Guardian violations for Munshi;
  - `python -m munshi.demo` runs all 15 scenes (press A for autoplay) with no console errors.

---

## 1. LLM-written drafts that the Guardian still checks (highest value)

**Why.** Today every draft is a template. `llm.chat()` exists and `negotiator.draft()` already calls it when `LLM_API_KEY` is set, but that path has never run. Judges will ask "where is the agent?".

**Files.** `munshi/llm.py`, `munshi/agents/negotiator.py`, and a new `tests/test_llm_drafts.py`.

**Do.**
- `llm.chat`:
  - add a timeout (8 s) and return `None` on any exception, so the demo never hangs or crashes;
  - cache results by `(system, user)` within the process.
- After the LLM writes a draft, **fact-check it** before using it:
  - the rupee amount and the invoice id(s) from `ctx` must appear in the text;
  - it must not mention any other amount;
  - `guardian.check(text, tone)` must pass.
  - If any check fails, fall back to the template and log the reason.
- Never let the LLM write a `Tone.FORMAL` draft. The legal notice stays a template.
- Write in the debtor's language: `hinglish`, `hi`, `mr`, `ta` (see `Debtor.language`).
- Add a setting `MUNSHI_LLM_DRAFTS=true|false`, default false. The Gym must always use templates so it stays deterministic and free; pass a flag or patch it in the Gym.
- Tests: monkeypatch `llm.chat` to return good, bad-amount and threatening texts, and assert that the template fallback happens for the last two.

**Done when** setting a key in `.env` produces natural drafts in the demo, a bad LLM answer silently falls back to the template, and every test is offline.

## 2. Marathi templates (small, visible)

**Why.** Anil Patil's language is `mr`, but there are no Marathi templates, so he gets Hinglish. A judge from Maharashtra will notice.

**Files.** `munshi/agents/negotiator.py` (add `TEMPLATES_MR` like `TEMPLATES_TA`) and one test.

**Do.** Devanagari script, with business words kept as people say them (₹, invoice ids). Mark the templates "needs native review" in a comment, like the Tamil ones. Generalise the table lookup so adding a language needs one dict.

## 3. Hosted demo link (needed so judges can try it later)

**Why.** It only runs on the laptop today.

**Findings that block hosting as-is:**
- `server.py` binds `127.0.0.1` and keeps **one global `SESSION`**. Two judges on the link would share one chat and reset each other.
- The `/api/events` stream is global too, so one visitor would see another's live log.

**Files.** `munshi/demo/server.py`, plus a new `Dockerfile` and a deploy note in the README.

**Do.**
- Per-visitor sessions: a random cookie mapped to a `DemoSession`.
  - Build the first one once, then `copy.deepcopy` the snapshot for each new visitor, so creating one is instant and doesn't call SIE.
  - Limit to about 50 sessions, evict the least recently used, and expire after 30 minutes.
- Scope events per session: tag `events.emit` with a session id, using a contextvar or thread-local set by the request handler, and filter in `_events()`.
- Read the bind address and port from env (`HOST`, `PORT`). Keep the default `127.0.0.1:8000`.
- Use SIE serverless through env keys; the demo already falls back if SIE is down.
- A small Dockerfile (python:3.12-slim). Deploy anywhere that runs a container, such as Render, Railway or Fly.

**Done when** two browsers on the hosted URL each have their own chat and log, and reset in one leaves the other alone.

## 4. A bigger labelled reply set, and SIE vs fallback accuracy

**Why.** "86% intent accuracy" comes from 5 scripted replies. It needs a real test set to be believable, and the comparison shows what SIE adds.

**Files.** New `data/replies_labelled.csv` (text, intent, language), a new `munshi/eval_intents.py`, and a test that only checks that the file loads.

**Do.**
- Write 80–120 replies across all 7 intents. Use Hinglish, Hindi in Devanagari, Marathi, Tamil, typos and voice-note style ("haan bhai dekhta hu").
- Include hard cases:
  - sarcasm;
  - "bhej diya" with no proof;
  - an order mixed with a promise;
  - grief said indirectly ("ghar mein shok hai").
- `python -m munshi.eval_intents` prints per-intent precision and recall and a confusion matrix, run twice: with SIE (`classify`) and with the offline fallback.
- Put the headline numbers in the README Evaluation section.

## 5. Offline payer matching for VPA and shop-name formats

**Finding.** Offline (no SIE), these go to the owner as "unmatched" instead of matching:
- `... from VPA laxmi.iyer@okaxis` (payer parsed as `laxmi.iyer`, confidence 0.23)
- `... by NEFT-IYER STORES-CHN` (payer `IYER STORES`, confidence 0.47)

They're safe, because Munshi asks rather than guesses, but they're weak. Live SIE probably handles them; nobody has tested that.

**Files.** `munshi/agents/reconciler.py` and `tests/test_reconciler_formats.py`.

**Do.**
- Normalise VPA handles: split on `.`, `_` and digits, and drop the `@bank` part.
- Score against the name, the shop and the aliases **separately**, taking the best, instead of one long profile string; the long string dilutes the overlap score.
- Keep the 0.5 cut-off and the "never guess" rule.
- Add the 5 `MESSY` SMS from `index.html` as test cases.

## 6. Real WhatsApp through the Twilio sandbox (the "wow" moment, more work)

**Why.** A judge scans a QR code, joins the sandbox, and plays a debtor from their own phone.

**Files.** New `munshi/whatsapp.py` (webhook), and a small hook in `server.py`. Talk to Claude before touching `session.py`.

**Do.**
- Add a `POST /twilio/inbound` webhook: map the sender's number to a debtor (a demo setting, e.g. "this number plays Ramesh"), then call `SESSION.debtor_text(...)`.
- Outbound: when the owner sends a draft to that debtor, also send it by Twilio. Only to numbers that joined the sandbox.
- Keep the keys in `.env`. Verify the Twilio signature on the webhook.
- Never message any number that hasn't opted in.

## 7. LLM-played Gym personas (later)

`gym.Persona.react` is scripted. An LLM persona with hidden ground truth (when they'd really pay, how they react to tone) makes the Gym harder to game. Keep scripted personas as the default and in the tests, and make the LLM personas opt-in.

---

## Already done (don't redo)

- Live SSE agent log, khata OCR scene, the draft flight, and the 15-scene walkthrough
- Promise closing (kept or broken), silence escalation, formal notice sent once (`pipeline.py`)
- The Gym's reminder-bot baseline (`gym.compare()`)
- The "A week later" autopilot scene (`/api/week`)

---

# Review of Kiro's work (6 Dec 2026, `c58ccfb`..`4b5b275`)

All 7 tasks landed in 6 commits. What I checked:
- `pytest`: 189 passed, all offline.
- `python -m munshi.gym`: same numbers as before, 0 Guardian violations.
- `python -m munshi.preflight`: all 15 scenes pass in-process.
- `python -m munshi.eval_intents` against live SIE: 76.8%, the same as the README.

The work is solid. The fallbacks are careful, the WhatsApp module has real safety rules, and the LLM paths are off by default and kept out of the Gym. The items below are what I'd fix before demo day, most important first. Each one is a task: same ground rules as above.

## R1. The hardship safety rule only reads Roman script (safety, do first)

**Finding.** With live SIE, **5 of 16** hardship replies are misread, and Munshi would keep pressing those people:
- `घर में किसी का देहांत हो गया है, अभी बात नहीं कर पाऊँगा` read as excuse
- `बीमारी की वजह से दुकान एक महीने से बंद है` read as excuse
- `pati ke jaane ke baad sab bikhar gaya hai, thoda samay do` read as excuse
- `dukaan mein aag lag gayi, sab jal gaya` read as dispute
- `baadh mein poora stock kharab ho gaya, kuch nahi bacha` read as new_order

`HARDSHIP_RE` in `negotiator.py` has no Devanagari or Tamil words, and nothing for fire, flood or widowhood.

**Do.**
- Add hardship words in:
  - Devanagari: देहांत, निधन, बीमार, बीमारी, अस्पताल, आजारी, दवाखाना, दुःखद;
  - Tamil: மருத்துவமனை, இறந்து, வெள்ளம்;
  - Roman: aag lag, jal gaya, baadh, flood, fire, pati/patni ke jaane, dehant.
- Match the Indic words without `\b`, which doesn't work well on Indic text.
- Add a test: every `hardship` row in `data/replies_labelled.csv` must classify as hardship **offline**.
- Check the false alarms: run `--errors` and make sure no promise or excuse row turns into hardship.
- Re-run the eval and update the README table.

## R2. Three README sentences don't match the code (honesty)

- "3 of 16 grief or illness messages were read as an excuse" is wrong: 5 were missed (3 read as excuse, 1 as dispute, 1 as new_order). After R1, write the new number.
- "Munshi sends nothing to anyone it is unsure about" isn't implemented. `classify_reply` drops the SIE score and acts on any label. Either:
  - add a cut-off: below about 0.35, return `Intent.OTHER`, which goes to the owner; add a test and re-run the eval; or
  - delete the sentence.
- "Measured on 5 Dec": the run was on 6 Dec.
- The roadmap line "drafts in Hindi and Marathi" is half done: Marathi templates exist now.

## R3. The Guardian can't read the languages the LLM now writes in (safety)

**Finding.** LLM drafts are written in `hi`, `mr` and `ta`, but every `guardian.RULES` regex is in Roman script. A Devanagari draft that says पोलिस, कोर्ट, जेल or बदनाम passes `check_draft`.

**Do (either one).**
- Add Devanagari and Tamil equivalents to every Guardian rule (threat, shaming, third party, abuse, fake legal), with one test per rule per script; or
- until that's done, allow LLM drafts only when `debtor.language in ("hinglish", "en")`, and use templates for everyone else.

**Also.** `check_draft` doesn't check:
- the date: the LLM can write "kal tak" when the plan said `ask_date`. If the text names a date, it must be `ask_date`.
- the name: the debtor's first name must appear, and no other debtor's name.

## R4. `/stage` is open when `MUNSHI_STAGE_KEY` is empty (security)

**Finding.** In `server.py` `_stage()`, the key is only checked when it's set. On a public URL, anyone who visits `/stage` drives the session wired to real phones. They can approve drafts that go out on WhatsApp, or reset the session mid-demo.

**Do.**
- If `MUNSHI_PUBLIC_URL` is set (that is, it's hosted), refuse to turn WhatsApp on without a stage key: log why and run without it.
- Generate a random key and print it on startup if none is given.
- Add a test: hosted with no key means no stage session.

## R5. Bots and health checks can push a judge out (hosting)

**Finding.** `GET /` and `GET /api/events` with no cookie each create a session. With `MUNSHI_MAX_SESSIONS=50`, 50 cookie-less hits evict the least recently used real visitor. Health checks, link-preview bots and crawlers can do that while a judge reads the screen. Their next click lands in a fresh 8 AM session with no warning.

**Do.**
- Have `/` set a cookie with a new sid but create no session.
- Create the session on the first `/api/*` call that carries that cookie.
- Only evict sessions idle for more than 5 minutes. If none qualify, serve a shared read-only demo session instead.
- Add a test: 100 cookie-less `GET /` requests leave an existing session's chat intact.

## R6. "Never match on a shared surname" only holds offline (correctness)

**Finding.** In `reconciler.match` the score is `max(model, lexical)`. The surname guard lives in `name_similarity`, the lexical score. With live SIE, a high rerank score for `RAJESH KUMAR` against `Ramesh Kumar` still wins. The commit title promises more than the code does.

**Do.**
- When the model's best name for a debtor has a lexical score of 0 (shared surname only), cap the model score below the 0.5 cut-off, unless there's a known alias or an exact amount.
- Test it by monkeypatching `sie.is_live`, `sie.embed` and `sie.rerank`, so it stays offline.

## R7. Promises read as "already paid" (accuracy)

**Finding.** With live SIE, 5 of 16 promises are read as `paid_claim`, for example `kal shaam tak transfer kar dunga` and `bhai 20 tarikh ko paisa aa jayega`. The promise date is lost, and Munshi asks for proof of a payment that hasn't happened. New orders get the same confusion (3 of 16).

**Do.** Add a future-tense rule before the model. These mean it's not a `paid_claim`:
- Roman: dunga, dungi, denge, de deta hu, kar dunga, bhej dunga, aa jayega, `<date> tak`;
- Devanagari: दूँगा, दूंगा, देंगे, पाठवतो, देतो.

Re-run the eval and keep the per-language numbers in the README.

## R8. Smaller fixes

- **LLM personas.**
  - `llm.chat` caches by `(system, user, temperature)`, so at temperature 0.9 a persona gives the same reply to the same nudge every time. Add `cache=False` for persona calls.
  - The reminder-bot run asks the LLM to word replies the bot never reads. Skip `_voice` when `policy == "reminder_bot"`.
- **WhatsApp relay race.** In `do_POST`, `before` (the chat lengths) is read **outside** `entry.lock`. Two quick posts on the stage session can send a draft twice or skip one. Move it inside the lock.
- **Eval matrix.** The confusion table leaves out an `other` column, so replies read as `other` don't show up anywhere. Add the column.
- **LLM cache size.** `llm._cache` grows forever on a hosted server. Cap it at about 500 entries.

## Order

1. R1, R2 and R3 together: they touch the same claims, and R1 changes the numbers that R2 writes down.
2. R4 and R5 before sharing the hosted link.
3. R6 and R7.
4. R8 whenever there's time.

After each one, re-run `python -m munshi.preflight` against the running server.

---

# Round 2 review (6 Dec 2026, `7ddde5f`..`b7185dc`)

R1–R8 are all addressed. I checked:
- `pytest`: 386 passed.
- The Gym: 0 Guardian violations.
- `eval_intents` against live SIE: 84.8% with SIE and 58.9% offline, the same as the README.

The README caveats are honest, and dropping the confidence cut-off after measuring it was the right call.

**Fixed by Claude:** the UI crashed on the new 503 "busy" reply. It replaced the page state with the error object. Now it keeps the last state and shows a short notice. That fix was in `index.html`, which was off limits to Kiro.

## R9. The promise rule was tuned on the test set too

The future-tense rule was written after reading the misses in `replies_labelled.csv`, the same way the hardship words were. The README warns about this for hardship only.

**Do.**
- Add the same caveat for promises.
- Better: write about 40 new replies in `data/replies_holdout.csv` **without** looking at the current misses, and report accuracy on that file separately. Don't tune on it.

## R10. Two word-list false alarms

- Guardian: `अटक` (arrest) also blocks the Marathi `अटकलेले`, which means "stuck" or "pending", a normal word in a payment reminder. Marathi LLM drafts would often fall back to the template. Match `अटक` only as a whole word (followed by a space, punctuation or the end of the text), or use `अटक कर`, `अटक होईल`.
- Hardship: `दुख`/`दुःख` fires on "मुझे दुख है कि देर हुई" ("sorry for the delay"), and `\bfire\b` fires on "fire sale". Each one pauses a debtor who just promised. Use phrases instead (`दुःखद`, `दुख की घड़ी`, `caught fire`, `aag lag`), and add these sentences as tests that must **not** be read as hardship.

## R11. New orders are still the weakest intent (4 of 16 misread with SIE)

For example, `agle hafte payment kar dunga, abhi 30 bag aur bhej do` is read as partial_payment, so the Credit Gate never runs.

**Do.** Add an order rule before the model: an order word plus a request means `new_order`.
- Order words: bhej do, chahiye, aur, maal, stock, order, udhaar pe, पाठवा, भेज दो, அனுப்புங்கள்.
- A request means an imperative ("send") or "chahiye" ("need").

Write held-out examples (R9) before tuning.

## What still needs a person, not Kiro

- A native Marathi and Tamil speaker to read the templates and the Guardian word lists.
- One real run with an LLM key (drafts, and `--llm-personas`).
- One real Twilio sandbox run from a phone.
- Real customer replies for the test set.

---

# Round 3 review (`23349e8`..`b29da12`)

R9–R11 are done. I re-ran all of these and got the same numbers:
- `pytest`: 438 passed.
- The Gym: 0 Guardian violations.
- The tuned-on set: 88.4% with SIE.
- The held-out set: 77.1% with SIE.

The README now separates the two sets and says which rules were fitted to which.

**Fixed by Claude:** the order rule read requests for more *time* as orders. "bhai thoda aur time chahiye" has "aur" and "chahiye", so it became `new_order`, and the demo showed "Credit Gate: Sharma ji ko ₹0 aur chahiye". `TIME_ASK_RE` now excludes these, with 5 tests. Neither eval set changed.

**Lesson for next time:** a rule that skips the model needs tests for the common phrases it must *not* catch. The positive examples alone aren't enough.
