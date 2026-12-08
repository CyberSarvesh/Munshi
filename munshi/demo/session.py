"""Demo session: the owner's WhatsApp chat with Munshi, plus each debtor's chat with the business.

All the thinking is done by the real agents (Pipeline, Strategist, Guardian, Credit Gate, ...).
This file only turns their output into WhatsApp-style messages and parses the owner's replies.
Nothing is ever sent anywhere: every "send" lands in an on-screen debtor chat.
"""
from __future__ import annotations

from ..fmt import inr

import copy
import json
import re
from datetime import timedelta

from pathlib import Path

import os

from .. import events, sie, voice
from .. import mock_data as m
from ..agents import credit_gate, guardian, negotiator, reader
from ..agents.strategist import SILENCE_DAYS
from ..memory import RelationshipMemory
from ..pipeline import Pipeline
from . import owner_agent
from .owner_agent import OwnerAgent

# The owner telling Munshi to leave someone alone (Hinglish, English, Hindi, Marathi, Tamil).
STOP_RE = re.compile(r"mat (?:chase|bhej|bolo|pareshan|tang)|(?:reminder|message)s? band|band karo|rok do|ruk jao|"
                     r"chhod do|don'?t (?:chase|send|remind)|stop (?:chasing|reminding|reminders|messaging)|"
                     r"मत भेजो|परेशान मत|रोक दो|त्रास देऊ नको|पाठवू नको|தொந்தரவு செய்ய வேண்டாம்|அனுப்ப வேண்டாம்")
from ..promises import parse_amount, reliability_score
from ..schemas import Decision, Intent, Invoice, Tone

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
KHATA = SAMPLES / "khata_page.png"           # handwritten-style page whose lines match the demo ledger
AGENT_ON = os.getenv("MUNSHI_AGENT", "on").lower() != "off"     # the LLM owner agent; off = command parser only
BUSINESS = "Gupta Agencies"
OWNER = "Rajesh Gupta"
# What happens while the owner is busy for a week (day offset -> bank SMS). Everything else is Munshi's own reasoning.
WEEK_SMS = {2: ["UPI/CR/556677/K IYER/SBI Rs 15000.00 credited on 07-12-2026"]}
TONE_EMOJI = {Tone.WARM: "🟢", Tone.FIRM: "🟠", Tone.PLAN: "🔵", Tone.FORMAL: "🔒",
              Tone.PAUSE: "⏸️", Tone.ESCALATE: "📞"}
VIOLATION_TEXT = {
    "threat": "isme **dhamki** hai",
    "shaming": "isme **badnaami / sharminda** karne wali baat hai",
    "third_party": "isme **kisi aur ko involve** karne ki baat hai",
    "abuse": "isme **gaali** hai",
    "fake_legal": "isme **jhooti legal dhamki** hai",
    "formal_needs_owner": "formal notice sirf **aapki approval** se jaata hai",
    "contact_while_paused": "is debtor ko abhi **message nahi** bhejna chahiye",
}


def _scorecard() -> dict | None:
    """The last saved Owner Agent scorecard (python -m munshi.eval_agent --save), for the demo's finale."""
    try:
        return json.loads((Path(__file__).resolve().parents[2] / "data" / "agent_scorecard.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class DemoSession:
    agent_turns = 0                       # free-text turns this visitor used; survives Reset (see owner_agent.budget)
    noted: tuple | None = None            # (debtor id, note) code saved from the owner's latest words

    def __init__(self, use_memory: bool = True) -> None:
        self.use_memory = use_memory
        self._snap: dict | None = None    # the fresh 8 AM state, built once (SIE calls) and copied on reset
        self.reset()

    def fork(self) -> "DemoSession":
        """A new visitor's session at 8 AM: copies the stored snapshot, so it is instant and makes no SIE call."""
        new = object.__new__(type(self))
        new.__dict__.update(copy.deepcopy(self._snap))
        new._snap = self._snap        # shared and never modified: reset() always deep-copies from it
        return new

    # ------------------------------------------------------------ setup
    def reset(self) -> None:
        if self._snap is not None:        # instant reset: a live demo must not wait on the network
            self.__dict__.update(copy.deepcopy(self._snap))
            return
        self.debtors = copy.deepcopy(m.DEBTORS)
        self.invoices = copy.deepcopy(m.INVOICES)
        self.promises = copy.deepcopy(m.PROMISES)
        self.day = m.TODAY
        mem = None
        if self.use_memory:
            mem = RelationshipMemory()
            mem.add_many([(d.id, n, "note") for d in self.debtors for n in d.notes] + list(m.MEMORY))
        self.pipe = Pipeline(self.debtors, self.invoices, self.promises, BUSINESS, mem)
        self.owner_chat: list[dict] = []
        self.debtor_chats: dict[str, list[dict]] = {d.id: [] for d in self.debtors}
        self.trace: list[str] = []
        self.minutes = 8 * 60
        self.focus: dict | None = None
        self.status: dict[str, str] = {}
        self.items: list[Decision] = []
        self.decs: dict[str, Decision] = {}
        self.suggestions: list[str] = []               # next steps the owner agent offers (buttons)
        self._morning()
        self._snap = copy.deepcopy({k: v for k, v in self.__dict__.items() if k != "_snap"})

    def _clock(self) -> str:
        h, mi = divmod(self.minutes, 60)
        self.minutes += 1
        return f"{(h - 1) % 12 + 1}:{mi:02d} {'AM' if h < 12 else 'PM'}"

    def _say(self, text: str, who: str = "munshi", **extra) -> None:
        self.owner_chat.append({"who": who, "text": text, "time": self._clock(), **extra})

    def _to_debtor(self, did: str, text: str, who: str = "business", tone: Tone | None = None,
                   expect_reply: bool = True, voice_note: dict | None = None) -> None:
        msg = {"who": who, "text": text, "time": self._clock()}
        if voice_note:
            msg["voice"] = voice_note                # {"src": sample audio or None, "engine": "sie" | ...}
        self.debtor_chats[did].append(msg)
        if who == "business" and expect_reply:       # a thank-you starts no silence clock
            self.pipe.record_sent(did, self.day, tone)

    def _t(self, line: str) -> None:
        self.trace.append(line)
        events.emit("trace", n=len(self.trace), line=line)

    def _deb(self, did: str):
        return next(d for d in self.debtors if d.id == did)

    def _morning(self) -> None:
        brief, text, decs = self.pipe.morning(self.day)
        self.brief = brief
        self.decs = {d.debtor_id: d for d in decs}
        self.items = list(brief.chase)
        self._say(text)
        self._t(f"brief -> {len(brief.chase)} drafts, {len(brief.owner_only)} owner-only")
        for d in brief.chase:
            if negotiator.written_by(d.draft) != "template":
                self._t(f"negotiator -> {d.debtor_id} draft worded by an LLM on SIE, facts checked")

    def _find(self, query: str) -> Decision | None:
        q = query.strip().lower()
        if q.isdigit():
            n = int(q)
            if not 1 <= n <= len(self.items):
                return None
            d = self.items[n - 1]
            return self.decs.get(d.debtor_id, d)      # today's plan, even if it changed since the brief
        for d in self.debtors:
            if q and (q in d.name.lower() or q in d.shop.lower()) and d.id in self.decs:
                return self.decs[d.id]
        return None

    # ------------------------------------------------------------ owner side
    def owner_text(self, raw: str) -> None:
        t = raw.strip()
        if not t:
            return
        self._say(t, "owner")
        self.suggestions = []
        low = t.lower()

        if self.focus and self.focus["kind"] == "safe" and re.fullmatch(r"(haan|ha|yes|ok|okay|han)\.?", low):
            return self._safe_version()
        edit = re.match(r"^\s*(\d)\s*(?:--|—|–|-|:)\s*(.+)$", t, re.S)
        if edit:
            return self._edit(int(edit.group(1)), edit.group(2))
        why = re.match(r"^\s*why\s+(.+?)\??\s*$", low)
        if why and self._find(why.group(1)):
            return self._why(why.group(1))
        if low in ("approve", "plan") and self.focus and self.focus["kind"] == "formal":
            return self._formal(low)
        if low in ("ok", "okay", "confirm") and self.focus and self.focus["kind"] == "order":
            return self._confirm_order()
        if low in ("a", "b", "c") and self.focus and self.focus["kind"] == "dispute":
            return self._dispute_choice(low)
        if re.fullmatch(r"[123]", low):
            return self._number(int(low))
        d = self._find(low)
        if d:
            return self._card(d)
        # Anything else is free text. If the owner says a customer is ill, grieving, or not to be chased, code
        # saves it and re-plans first, so the pause never depends on the LLM choosing to call a tool.
        self._owner_note(t)
        # Then the owner agent (an LLM on SIE with Munshi's tools) answers.
        limit = None
        if AGENT_ON:
            limit = owner_agent.budget(self)
            if not limit:
                if OwnerAgent(self).run(t):
                    return
                self.agent_turns -= 1          # the LLM was not reachable: that turn cost nothing
        self._say((f"{limit} " if limit else "Main samajh nahi paya 🙏 ") +
                  "Try: *1* (draft bhejo) · *why 1* · *why meena* · *sharma* · *OK*")

    def _owner_note(self, t: str) -> None:
        low = t.lower()
        named = [d for d in self.debtors
                 if any(re.search(rf"\b{re.escape(w)}\b", low) for w in (d.name.split()[0].lower(), d.shop.split()[0].lower()))]
        stop = STOP_RE.search(low)
        if len(named) != 1 or not (stop or negotiator.HARDSHIP_RE.search(t)):
            return
        d = named[0]
        note = f"Owner, {self.day:%d %b}: {' '.join(t.split())[:200]}"
        if note not in d.notes:
            d.notes.insert(0, note)
            if self.pipe.memory:
                self.pipe.memory.add(d.id, note, "owner")
        if stop:
            self.status[d.id] = "paused"
        old = self.decs.get(d.id)
        new = self.pipe.decide_one(d.id, self.day)
        if new:
            self.decs[d.id] = new
        self._t(f"strategist -> {d.id} re-planned after the owner's words: "
                f"{old.tone.value if old else '-'} -> {'paused by owner' if stop else (new.tone.value if new else '-')}")
        if self.focus and self.focus.get("did") == d.id:
            self.focus = None
        self.noted = (d.id, note)

    def _number(self, n: int) -> None:
        f = self.focus
        if f and f["kind"] == "draft":
            if n == 1:
                return self._send(f["did"])
            if n == 2:
                return self._say("Likhiye: *2 -- aapka naya message*")
            self.focus = None
            self.status[f["did"]] = "skipped"
            return self._say("Skip kar diya ⏭️")
        if 1 <= n <= len(self.items):
            return self._send(self.items[n - 1].debtor_id)
        self._say("Is number ka koi draft nahi hai.")

    def _why(self, who: str) -> None:
        d = self._find(who)
        if not d:
            return self._say(f"'{who}' nahi mila. Try *why 1* ya *why meena*.")
        self._card(d)

    def _card(self, d: Decision) -> None:
        deb = self._deb(d.debtor_id)
        if self.status.get(d.debtor_id) == "settled":         # the morning's plan is history: nothing is owed now
            if self.focus and self.focus.get("did") == d.debtor_id:
                self.focus = None
            return self._say(f"**{deb.name} -- settled** ✅\n- Pura paisa aa gaya, koi invoice baaki nahi\n\n"
                             "Koi reminder nahi jayega. Chahein toh ek *thank-you* bhej sakte hain.")
        lines = [f"**{deb.name} -- {d.tone.value}** {TONE_EMOJI[d.tone]}"]
        lines += [("📝 " + e[8:]) if e.startswith("Memory: Owner,") else ("🧠 " + e[8:]) if e.startswith("Memory: ")
                  else f"- {e}" for e in d.evidence]
        lines.append("")
        if d.tone in (Tone.WARM, Tone.FIRM, Tone.PLAN):
            lines += [self._draft_label(d.draft), f"_{d.draft}_", "",
                      "Reply **1** to send · **2** to edit · **3** to skip"]
            self.focus = {"kind": "draft", "did": d.debtor_id}
        elif d.tone == Tone.FORMAL:
            lines += ["🔒 **Owner approval required.** Friendly aur firm messages kaam nahi aaye.", "",
                      "Draft (MSMED Act-aware):", f"_{d.draft}_", "",
                      "Type **APPROVE** to send. Or reply **PLAN** to offer instalments first."]
            self.focus = {"kind": "formal", "did": d.debtor_id}
        elif d.tone == Tone.ESCALATE:
            lines += ["Main koi message nahi bhejunga. Aap decide karein: personal call ya visit?"]
        else:
            lines += ["Main koi message nahi bhejunga. Suggestion: ek **personal call** karein, "
                      "paise ki baat baad mein."]
        self._say("\n".join(lines))
        self._t(f"strategist -> {d.debtor_id} {d.tone.value}")

    @staticmethod
    def _draft_label(text: str) -> str:
        by = negotiator.written_by(text)
        if by == "sie":
            return "Draft (worded by Gemma on SIE · amount, invoice and date checked against the books):"
        if by == "external":
            return "Draft (worded by an LLM · amount, invoice and date checked against the books):"
        return "Draft:"

    # ------------------------------------------------------------ owner actions
    def _send(self, did: str, approved: bool = False) -> None:
        d = self.decs[did]
        deb = self._deb(did)
        if self.status.get(did) == "settled":
            return self._say(f"{deb.name} ne already paisa de diya hai. Reminder nahi bhejunga ✋")
        if self.status.get(did) == "paused":
            return self._say(f"{deb.name} ke reminders aapne rok rakhe hain ✋ Nothing sent.")
        if d.tone in (Tone.PAUSE, Tone.ESCALATE) or not d.draft.strip():
            return self._say(f"{deb.name} ke liye abhi koi message nahi hai (plan: {d.tone.value}). Nothing sent.")
        res = guardian.check(d.draft, d.tone, owner_approved=approved)
        self._t(f"guardian -> {'ok' if res.ok else res.violations}")
        if not res.ok:
            return self._blocked(d, res.violations)
        self._to_debtor(did, d.draft, tone=d.tone)
        self.status[did] = "sent"
        self.focus = None
        self._say(f"✅ Sent to {deb.name}.")

    def _blocked(self, d: Decision, violations: list[str]) -> None:
        shown = [v for v in violations if v != "formal_needs_owner"] or violations   # lead with the real problem
        why = ", ".join(VIOLATION_TEXT.get(v, v) for v in shown)
        self.focus = {"kind": "safe", "did": d.debtor_id}
        self._say(f"🛑 Yeh message nahi bhej sakta -- {why}. Isse rishta bhi bigdega aur legal risk bhi hai.\n"
                  "Kya main firm lekin respectful version likhun? Reply **haan**.")

    def _edit(self, n: int, text: str) -> None:
        f = self.focus
        # "2 -- ..." edits the card the owner is looking at (a draft or a formal notice)
        d = self.decs[f["did"]] if f and f["kind"] in ("draft", "formal") and n == 2 else \
            (self.items[n - 1] if 1 <= n <= len(self.items) else None)
        if not d:
            return self._say("Is number ka koi draft nahi hai.")
        new = re.sub(r"^(likh do|likho|write)\s*", "", text.strip(), flags=re.I).strip(" \"'“”‘’")
        res = guardian.check(new, d.tone)
        self._t(f"guardian -> {'ok' if res.ok else res.violations}")
        if not res.ok:
            return self._blocked(d, res.violations)
        d.draft = new
        self.focus = {"kind": "draft", "did": d.debtor_id}
        self._say(f"✏️ Draft update:\n_{new}_\n\nReply **1** to send · **3** to skip")

    def _safe_version(self) -> None:
        d = self.decs[self.focus["did"]]
        deb = self._deb(d.debtor_id)
        firm = Decision(d.debtor_id, Tone.FIRM, d.reason, d.evidence)
        d.tone, d.draft = Tone.FIRM, negotiator.draft(firm, deb, self.pipe._context(deb, self.day))
        self.focus = {"kind": "draft", "did": d.debtor_id}
        self._say(f"Yeh raha firm lekin respectful version:\n_{d.draft}_\n\nReply **1** to send · **3** to skip")

    def _formal(self, choice: str) -> None:
        d = self.decs[self.focus["did"]]
        deb = self._deb(d.debtor_id)
        if choice == "approve":
            res = guardian.check(d.draft, Tone.FORMAL, owner_approved=True)
            self._t(f"guardian -> formal, owner_approved, {'ok' if res.ok else res.violations}")
            if not res.ok:
                return self._blocked(d, res.violations)
            self._to_debtor(d.debtor_id, d.draft, tone=Tone.FORMAL)
            self.status[d.debtor_id] = "sent"
            self.focus = None
            return self._say(f"✅ Formal notice {deb.name} ko bhej diya. Yeh aapki approval se gaya hai.")
        plan = Decision(d.debtor_id, Tone.PLAN, d.reason, d.evidence)
        d.tone, d.draft = Tone.PLAN, negotiator.draft(plan, deb, self.pipe._context(deb, self.day))
        self.focus = {"kind": "draft", "did": d.debtor_id}
        self._say(f"Pehle instalment offer:\n_{d.draft}_\n\nReply **1** to send · **3** to skip")

    def _confirm_order(self) -> None:
        f = self.focus
        deb = self._deb(f["did"])
        self.invoices.append(Invoice(f"INV-{700 + len(self.invoices)}", f["did"], f["amount"], self.day,
                                     self.day + timedelta(days=30), note="new order on credit"))
        self._to_debtor(f["did"], f"{deb.name.split()[0]} ji, order confirm ✅ ₹{inr(f['amount'])} ka maal bhej rahe hain. "
                                  "Dhanyavaad 🙏")
        self.focus = None
        self._say("✅ Order confirm. Naya invoice ledger mein add ho gaya.")

    def _dispute_choice(self, choice: str) -> None:
        did = self.focus["did"]
        deb = self._deb(did)
        msgs = {"a": f"{deb.name.split()[0]} ji, hum delivery challan check karke aapko bhej rahe hain 🙏",
                "b": f"{deb.name.split()[0]} ji, 10 bags ka credit note (₹6,000) bana rahe hain. Baaki bill theek rahega 🙏"}
        if choice == "c":
            self.focus = None
            return self._say("Theek hai, aap khud baat karenge. Main is invoice pe chup rahunga 🤐")
        self._to_debtor(did, msgs[choice])
        self.focus = None
        self._say(f"✅ {deb.name} ko bhej diya. Invoice pause hi rahega jab tak dispute close na ho.")

    # ------------------------------------------------------------ debtor side
    def debtor_voice(self, did: str, audio: bytes, fmt: str = "webm", src: str | None = None) -> None:
        """A voice note from a debtor: SIE Whisper writes it down, then it is handled like a typed reply."""
        deb = self._deb(did)
        text, engine = voice.transcribe(audio, fmt, deb.language)
        if not text:
            self._t("voice -> could not transcribe (SIE and Google unavailable)")
            self._to_debtor(did, "🎤 Voice note", "debtor", voice_note={"src": src, "engine": ""})
            return self._say(f"🎤 {deb.name} ne voice note bheja, par abhi main use sun nahi paaya. "
                             "Aap khud sun lein; maine kuch assume nahi kiya.")
        self._t(f"voice -> {engine}: \"{text}\"")
        self.debtor_text(did, text, voice_note={"src": src, "engine": engine})

    def spoken_brief(self) -> str:
        brief = getattr(self, "brief", None)
        if brief is None:
            return ""
        return voice.spoken_brief(brief, {d.id: d.name for d in self.debtors}, OWNER.split()[0])

    def debtor_text(self, did: str, text: str, voice_note: dict | None = None) -> None:
        text = text.strip()
        if not text:
            return
        deb = self._deb(did)
        self._to_debtor(did, text, "debtor", voice_note=voice_note)
        out = self.pipe.handle_reply(did, text, self.day)
        self._t(f"intent -> {out.intent.value}")
        if out.facts is not None:
            self._t(f"extract -> {out.facts.summary()}")
        self._t(f"action -> {out.action}")
        name = deb.name

        if out.intent in (Intent.PROMISE_TO_PAY, Intent.PARTIAL_PAYMENT) and out.promise:
            p = out.promise
            amt = p.amount or sum(i.outstanding for i in self.invoices if i.debtor_id == did)
            self._t(f"ledger -> {name}: open promise, due {p.due_on:%d-%b-%Y}")
            self._say(f"🤝 {name.split()[0]} ji ne **{p.due_on:%d %b}** ka promise kiya hai (₹{inr(amt)}). "
                      f"Main {p.due_on.day} tareekh ko check karunga. Tab tak koi reminder nahi.")
        elif out.intent == Intent.DISPUTE:
            inv = out.invoice or next((i for i in self.invoices if i.debtor_id == did and i.disputed), None)
            note = ""
            if self.pipe.memory:
                rec = self.pipe.memory.recall(did, "short supply dispute bags arrived", k=2)
                note = "".join(f"\n🧠 _{r}_" for r in rec)
            ref = f" ({inv.id}, ₹{inr(inv.outstanding)})" if inv else ""
            self.focus = {"kind": "dispute", "did": did}
            self._say(f"⚠️ **Dispute -- {name}{ref}**{note}\nMaine is invoice pe reminders **band** kar diye hain.\n\n"
                      "**A** -- Delivery challan check karke unko bhejo\n"
                      "**B** -- 10 bags ka credit note (₹6,000) offer karo\n"
                      "**C** -- Aap khud baat karoge")
        elif out.intent == Intent.HARDSHIP:
            self._say(f"🕊️ {name} ke ghar mein takleef lag rahi hai. Maine reminders **band** kar diye hain. "
                      "Ek personal call karein -- paise ki baat baad mein.")
        elif out.intent == Intent.PAID_CLAIM:
            f, inv = out.facts, out.invoice
            bits = ([f"₹{inr(f.amounts[0])}"] if f and f.amounts else []) + ([inv.id] if inv else [])
            claim = f" ({', '.join(bits)})" if bits else ""
            self._say(f"🔎 {name} ka kehna hai paisa bhej diya{claim}. Bank SMS check hone tak reminders **band**.")
        elif out.intent == Intent.NEW_ORDER and out.gate:
            self._gate_card(deb, out.gate, out.requested, did)
        else:
            self._say(f"ℹ️ {name}: _{text}_\nIntent: {out.intent.value}. Plan wahi rahega.")

    def _gate_card(self, deb, gate, requested: float, did: str) -> None:
        ev = "\n".join(f"- {e}" for e in gate.evidence)
        g = gate.verdict
        if g == credit_gate.Verdict.ALLOW:
            self.focus = {"kind": "order", "did": did, "amount": gate.limit}
            body = f"✅ **Allow.** {gate.reason}\nReply **OK** to confirm the order."
        elif g == credit_gate.Verdict.LIMIT:
            self.focus = {"kind": "order", "did": did, "amount": gate.limit}
            body = f"🟡 **Allow up to ₹{inr(gate.limit)}.** {gate.reason}\nReply **OK** to confirm that amount."
        else:
            body = f"⛔ **HOLD -- pehle purana baaki clear karein.** {gate.reason}"
        self._t(f"credit_gate -> {g.value} limit={inr(gate.limit)}")
        ask = f"₹{inr(requested)} aur chahiye" if requested > 0 else "aur maal chahiye (amount nahi bataya)"
        self._say(f"🚦 **Credit Gate -- {deb.name} ko {ask}**\n{ev}\n\n{body}")

    # ------------------------------------------------------------ khata photo (Reader)
    def khata_photo(self) -> None:
        self._say("Kal ka khata 📒", "owner", image="/samples/" + KHATA.name)

    def khata_read(self) -> None:
        text, how = sie.ocr(KHATA.read_bytes(), "png"), "SIE OCR"
        if not text:                                  # no SIE: read the page's typed transcript instead
            text, how = KHATA.with_suffix(".txt").read_text(encoding="utf-8"), "typed transcript (SIE offline)"
        entries = reader.parse_khata(text, self.debtors)
        self._t(f"reader -> {how}: {len(entries)} lines")
        lines, ok, review = [], 0, 0
        for e in entries:
            who = self._deb(e.debtor_id).name if e.debtor_id else e.name
            head = f"{who} · ₹{inr(e.amount)} {'jama' if e.kind == 'payment' else 'udhaar'}" + \
                   (f" · {e.on:%d %b}" if e.on else "")
            inv = self._books_match(e)
            if inv and not e.needs_review:
                ok += 1
                lines.append(f"✓ {head} -> {inv}")
            else:
                review += 1
                why = "naya naam, kaun hai? Main guess nahi karunga" if not e.debtor_id else "books se match nahi hua, check karein"
                lines.append(f"❓ {head} -> {why}")
        self._t(f"reader -> {ok} match the books, {review} need review")
        nl = "\n"
        self._say(f"📖 **Khata padh liya** -- {len(entries)} lines ({how}){nl}{nl.join(lines)}{nl}{nl}"
                  f"**{ok} of {ok + review}** entries already match your books."
                  + (f" {review} ko aap confirm karein." if review else ""))

    def _books_match(self, e: reader.LedgerEntry) -> str | None:
        invs = [i for i in self.invoices if i.debtor_id == e.debtor_id]
        if e.kind == "payment":
            return next((f"recorded on {i.id}" for i in invs if i.paid >= e.amount), None)
        return next((i.id for i in invs if i.amount == e.amount and i.issued_on == e.on), None)

    # ------------------------------------------------------------ bank SMS
    def sms(self, raw: str) -> None:
        raw = raw.strip()
        before = {i.id: i.outstanding for i in self.invoices}
        pay = self.pipe.ingest_sms(raw, self.day)
        if not pay:
            self._t("reconciler -> not a credit SMS, ignored")
            return self._say("📩 Yeh SMS paise aane ka nahi lagta. Ignore kar diya.")
        if not pay.matched_debtor:
            self._t(f"reconciler -> unmatched '{pay.payer_text}' conf={pay.match_confidence}")
            return self._say(f"💰 ₹{inr(pay.amount)} aaye from *{pay.payer_text}*, par match nahi hua. "
                             "Aap batao kisne diya? (Maine kuch assume nahi kiya.)")
        deb = self._deb(pay.matched_debtor)
        closed = [i.id for i in self.invoices if before.get(i.id, 0) > 0 and i.outstanding == 0]
        left = sum(i.outstanding for i in self.invoices if i.debtor_id == deb.id)
        applied = sum(before.get(i.id, 0) - i.outstanding for i in self.invoices if i.debtor_id == deb.id)
        extra = pay.amount - applied                          # more than was owed: the owner decides, Munshi never guesses
        kept = any(p.kept and p.debtor_id == deb.id for p in self.pipe.close_promises(self.day))
        if left == 0:
            self.status[deb.id] = "settled"
        else:                                                 # part paid: today's plan uses the new balance
            new = self.pipe.decide_one(deb.id, self.day)
            if new:
                self.decs[deb.id] = new
        if self.focus and self.focus.get("did") == deb.id:
            self.focus = None                                 # a card on screen shows the old balance
        self._t(f"reconciler -> {pay.payer_text} => {deb.name} conf={pay.match_confidence}"
                + (f", ₹{inr(extra)} more than owed" if extra >= 1 else ""))
        tail = (f"{deb.name.split()[0]} ji ka hisaab clear. Ab koi reminder nahi jayega." if left == 0
                else f"Baaki ₹{inr(left)}. Reminder dheere chalega.")
        promise = "Promise **kept** -- reliability score goes up.\n" if kept else ""
        self._say(f"💰 **Paisa aaya!** ₹{inr(pay.amount)} from *{pay.payer_text}* -> matched to **{deb.name}**"
                  f"{' (' + ', '.join(closed) + ')' if closed else ''} · confidence {pay.match_confidence:.2f}\n"
                  f"{'✔️ Invoice closed. ' if closed else ''}{promise}{tail}"
                  + (f"\n⚠️ Par **₹{inr(extra)} zyada** aaye (sirf ₹{inr(applied)} baaki tha). Maine yeh extra kisi "
                     "invoice mein nahi daala. Advance hai, kisi aur ka paisa hai, ya galti? Aap check kar lijiye."
                     if extra >= 1 else ""))

    # ------------------------------------------------------------ a week on autopilot
    def fast_forward(self, days: int = 7) -> None:
        """Run Munshi day by day while the owner is busy. It may only close loops and say thank you;
        every chase still waits for the owner in the next morning's brief."""
        start, log = self.day, []
        for k in range(1, days + 1):
            self.day = start + timedelta(days=k)
            self.minutes = 10 * 60 + k
            before = {d.id: reliability_score([p for p in self.promises if p.debtor_id == d.id]) for d in self.debtors}
            paid_today = []
            for raw in WEEK_SMS.get(k, []):
                pay = self.pipe.ingest_sms(raw, self.day)
                if pay and pay.matched_debtor:
                    paid_today.append(pay)
                    deb = self._deb(pay.matched_debtor)
                    self._t(f"reconciler -> {pay.payer_text} => {deb.name} conf={pay.match_confidence}")
                    log.append((self.day, f"💰 ₹{inr(pay.amount)} from *{pay.payer_text}* -> **{deb.name}**"))
                    if not sum(i.outstanding for i in self.invoices if i.debtor_id == deb.id):
                        self.status[deb.id] = "settled"
            for p in self.pipe.close_promises(self.day):
                deb = self._deb(p.debtor_id)
                now = reliability_score([q for q in self.promises if q.debtor_id == p.debtor_id])
                self._t(f"ledger -> {deb.name}: promise {'kept' if p.kept else 'broken'}, score {before[deb.id]:.2f} => {now:.2f}")
                log.append((self.day, f"{'🤝' if p.kept else '💔'} {deb.name.split()[0]} ji ne {p.due_on:%d %b} ka vaada "
                                      f"{'**nibhaya**' if p.kept else '**toda**'} · reliability "
                                      + (f"{now:.2f}" if now == before[deb.id] else f"{before[deb.id]:.2f} → {now:.2f}")))
            for pay in paid_today:
                deb = self._deb(pay.matched_debtor)
                left = sum(i.outstanding for i in self.invoices if i.debtor_id == deb.id)
                msg = (f"{deb.name.split()[0]} ji, ₹{inr(pay.amount)} mil gaye 🙏 Dhanyavaad! "
                       + (f"Baaki ₹{inr(left)} aaram se. " if left else "Hisaab clear. ") + f"-- {BUSINESS}")
                res = guardian.check(msg, Tone.WARM)
                self._t(f"guardian -> {'ok' if res.ok else res.violations}")
                if res.ok:
                    self._to_debtor(deb.id, msg, tone=Tone.WARM, expect_reply=False)
                    log.append((self.day, f"🙏 Thank-you bheja {deb.name.split()[0]} ji ko (aapne thank-you ki permission di hai)"))
            for d in self.debtors:
                if self.pipe.silent_days(d.id, self.day) == SILENCE_DAYS and \
                        sum(i.outstanding for i in self.invoices if i.debtor_id == d.id):
                    self._t(f"strategist -> {d.id} silent {SILENCE_DAYS} days, hand to owner")
                    log.append((self.day, f"🤐 {d.name}: {SILENCE_DAYS} din se jawab nahi. Ek aur reminder **nahi** -- "
                                          "yeh aapka call hai."))
            if k == days:
                for did, dec in self.decs.items():
                    if dec.tone == Tone.PAUSE and "hardship" in dec.reason.lower():
                        log.append((self.day, f"🕊️ {self._deb(did).name} ko ek hafta ho gaya. Ek call kar lijiye? "
                                              "Main ab bhi kuch nahi bhejunga."))
        self.minutes = 8 * 60
        body = "\n".join(f"**{d:%d %b}** · {t}" for d, t in log) or "Shaant hafta. Kuch naya nahi hua."
        self._say(f"📅 **Ek hafta baad** -- {start + timedelta(days=1):%d}–{self.day:%d %b}. Aap dukaan sambhal rahe the, "
                  f"maine hisaab:\n{body}\n\nBina aapki approval sirf thank-you gaya. Har message Guardian se check hua.")
        self._t(f"autopilot -> {days} days, {len(log)} events")
        self.focus = None
        self._morning()

    # ------------------------------------------------------------ state for the UI
    def chips(self) -> list[str]:
        """Quick-reply buttons for the owner, built from what is open right now (never a fixed list):
        the agent's own suggested next steps first, then the drafts still waiting, then questions it can answer."""
        out = list(self.suggestions)
        waiting = [(n, d) for n, d in enumerate(self.items, 1) if self.status.get(d.debtor_id, "") not in ("sent", "settled")]
        names = {d.id: d.name.split()[0] for d in self.debtors}
        for n, d in waiting[:2]:
            out += [str(n), f"why {names.get(d.debtor_id, n)}"]
        if AGENT_ON and sie.mode() == "live" and not self.suggestions:
            out += ["Kaun sabse zyada late hai?", "Is hafte kitna aayega?"]
        return list(dict.fromkeys(out))[:7]

    def state(self) -> dict:
        rows = []
        for d in self.debtors:
            owed = sum(i.outstanding for i in self.invoices if i.debtor_id == d.id)
            dec = self.decs.get(d.id)
            rows.append({"id": d.id, "name": d.name, "shop": d.shop, "city": d.city, "language": d.language,
                         "owed": owed, "tone": dec.tone.value if dec else "-",
                         "status": self.status.get(d.id, "")})
        from .. import sie
        return {"sie": sie.mode(), "day": f"{self.day:%a %d %b}", "owner": OWNER, "business": BUSINESS, "owner_chat": self.owner_chat,
                "debtor_chats": self.debtor_chats, "debtors": rows, "trace": self.trace[-40:], "trace_n": len(self.trace),
                "total_owed": sum(i.outstanding for i in self.invoices),
                "replies": [{"debtor_id": a, "text": b} for a, b, _ in m.REPLIES],
                "suggestions": self.suggestions, "chips": self.chips(),
                "scorecard": _scorecard(),
                "agent": AGENT_ON and sie.mode() == "live" and self.agent_turns < owner_agent.TURNS_PER_VISITOR,
                "voice": {"mic": sie.mode() == "live" or voice.google_available(),
                          "samples": voice.available_samples(),
                          "brief": bool(self.spoken_brief()) and voice.can_speak(self.spoken_brief())}}
