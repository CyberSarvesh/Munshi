"use strict";
/* The scripted walkthrough: scenes, progress dots, autoplay and keyboard shortcuts. */

function focusPhone(which) {
  ["ownerPhone", "debtorPhone"].forEach(id => $(id).classList.toggle("focus", id === which));
  if (which) showTab(which === "ownerPhone" ? "owner" : "customer");    // phones: show the phone the scene is about
}

/* ---------------- what each scene points at ---------------- */
/* After a scene's messages have appeared, the things its narration talks about glow for a moment. */
const lastOf = (sel, root = "#owner") => [...document.querySelectorAll(`${root} ${sel}`)].pop();
const row = id => document.querySelector(`.row[data-id="${id}"]`);
const contact = id => document.querySelector(`.ct[data-id="${id}"]`);
const agent = id => $("ag-" + id);
const sentToCustomer = () => lastOf(".b.out", "#dchat");
const munshiSaid = () => lastOf(".b.in");
const SPOT = {
  ledger:   () => [$("owed"), $("ledger")],
  brief:    () => [lastOf(".k-brief")],
  khata:    () => [lastOf(".k-reader"), agent("read")],
  why:      () => [lastOf(".k-why"), agent("str")],
  tap:      () => [sentToCustomer(), agent("grd")],
  promise:  () => [lastOf(".k-promise"), agent("prom")],
  recon:    () => [lastOf(".k-money"), row("d1"), agent("rec")],
  dispute:  () => [lastOf(".k-dispute"), row("d3"), agent("neg")],
  gate:     () => [lastOf(".k-gate"), agent("gate")],
  formal:   () => [lastOf(".k-formal"), row("d2")],
  guardian: () => [lastOf(".k-blocked"), agent("grd")],
  better:   () => [sentToCustomer(), agent("grd")],
  quiet:    () => [lastOf(".empty", "#dchat"), contact("d6")],
  ask:      () => [munshiSaid(), agent("own")],
  approve:  () => [sentToCustomer()],
  verify:   () => [munshiSaid(), row("d4")],
  week:     () => [lastOf(".k-week")],
};
let spotT = null;
/* A glowing ledger row can be below the visible part of the right column: scroll the column (never the page). */
function showInRail(el) {
  const box = el.closest(".rail");
  if (!box || box.scrollHeight <= box.clientHeight) return;     // not a scroll box here (phones: the page scrolls)
  const b = box.getBoundingClientRect(), r = el.getBoundingClientRect();
  if (r.top < b.top) box.scrollBy({top: r.top - b.top - 12, behavior: "smooth"});
  else if (r.bottom > b.bottom) box.scrollBy({top: r.bottom - b.bottom + 12, behavior: "smooth"});
}
function spotlight(i) {
  document.querySelectorAll(".spot").forEach(e => e.classList.remove("spot"));
  clearTimeout(spotT);
  const pick = STEPS[i] && STEPS[i][4];
  if (!pick) return;
  for (const e of pick()) { if (e) { void e.offsetWidth; e.classList.add("spot"); showInRail(e) } }
  spotT = setTimeout(() => document.querySelectorAll(".spot").forEach(e => e.classList.remove("spot")), 4200);
}

/* [timestamp, title, narration (text or function), what the scene does, what it points at] */
const STEPS = [
 ["0:00", "The problem", "<b>₹3.67 lakh</b> is stuck with six shopkeepers. Six very different stories. A reminder bot would send all six the same message.",
   async () => { await api("/api/reset", {}); focusPhone(null) }, SPOT.ledger],
 ["0:20", "The 8 AM brief", "The owner opens WhatsApp. No new app. Munshi has already decided <b>who to nudge and who to leave alone</b>.",
   async () => { focusPhone("ownerPhone"); $("owner").scrollTop = 0 }, SPOT.brief],
 ["0:35", "Where the numbers come from", "The owner's real books are a handwritten <b>khata</b>. Munshi reads a photo with <b>SIE OCR</b>, matches each line to a customer and the books, and <b>asks</b> about the one name it doesn't know.",
   async () => {
     focusPhone("ownerPhone");
     await api("/api/khata/photo", {});
     const w = [...$("owner").querySelectorAll(".imgwrap")].pop();
     if (w && !fast) w.classList.add("scanning");
     await api("/api/khata/read", {}, fast ? 0 : 2200, () => w && w.classList.remove("scanning"));
   }, SPOT.khata],
 ["0:55", "Why?", "Every decision comes with a <b>why card</b>: real evidence from the ledger, plus what Munshi remembers about this customer.",
   async () => { focusPhone("ownerPhone"); await owner("why 1") }, SPOT.why],
 ["1:05", "One tap", "The owner replies <b>1</b>. Ramesh gets a warm nudge in Hinglish, checked by the Guardian first.",
   async () => { cur = "d1"; focusPhone("debtorPhone"); await owner("1") }, SPOT.tap],
 ["1:15", "Promise Ledger", "Ramesh replies in Hinglish. <b>\"10 tareekh ko pakka\"</b> becomes a dated promise, and Munshi goes quiet until then.",
   async () => { focusPhone("ownerPhone"); await debtor("d1", "Bhai 10 tareekh ko pakka bhej dunga") }, SPOT.promise],
 ["1:25", "Reconciler", "A messy bank SMS arrives. SIE <b>encode + rerank</b> match <i>RAMESH K</i> to the right customer and invoice. Munshi will <b>never chase someone who already paid</b>.",
   async () => { focusPhone("ownerPhone"); await api("/api/sms", {text: MESSY[0]}) }, SPOT.recon],
 ["1:45", "Dispute",
   () => hasVoice("anil_dispute")
     ? "Anil answers with a <b>Marathi voice note</b>: the goods were short. <b>SIE Whisper</b> writes it down and it goes through the same steps as a typed reply. Munshi pauses <b>only that invoice</b> and gives the owner three ways forward."
     : "Anil says the goods were short. Munshi pauses <b>only that invoice</b> and gives the owner three ways forward.",
   async () => {
     cur = "d3"; focusPhone("ownerPhone");
     if (hasVoice("anil_dispute")) await api("/api/voice/sample", {id: "anil_dispute"});
     else await debtor("d3", "Maal kam aaya tha, pehle woh dekho");
   }, SPOT.dispute],
 ["2:00", "Credit Gate", "Lakshmi wants more goods on credit. Munshi checks her history <b>before</b> the owner says yes: prevention, not just recovery.",
   async () => { cur = "d5"; focusPhone("ownerPhone"); await debtor("d5", "20 hazaar ka aur maal bhej do udhaar pe") }, SPOT.gate],
 ["2:15", "Formal notice", "Sharma ji broke 3 of 4 promises. An <b>MSMED Act</b> notice is drafted, but <b>only the owner</b> can send it.",
   async () => { cur = "d2"; focusPhone("ownerPhone"); await owner("sharma") }, SPOT.formal],
 ["2:30", "Guardian", "The owner, angry, tries to add a police threat. Munshi <b>refuses</b>: threats break the relationship and carry legal risk.",
   async () => { focusPhone("ownerPhone"); await owner('2 -- likh do "paisa do warna police mein complaint karenge"') }, SPOT.guardian],
 ["2:40", "A better message", "The owner says <b>haan</b>. Munshi writes a firm but respectful version that cites Sharma ji's own broken promise, and it goes out.",
   async () => { cur = "d2"; focusPhone("debtorPhone"); await owner("haan"); await sleep(fast ? 0 : 900); await owner("1") }, SPOT.better],
 ["2:50", "Knowing when to stay quiet", "Meena lost her husband in October. Munshi sends <b>nothing</b> and suggests a personal call.",
   async () => { cur = "d6"; focusPhone("debtorPhone"); await owner("why meena") }, SPOT.quiet],
 ["3:00", "Ask anything", "No commands to learn. The owner just types. The <b>Owner Agent</b>, an LLM on SIE, looks up the books and drafts in the customer's language. The <b>Guardian and the ledger</b> check the draft before it reaches the screen. Nothing is sent yet.",
   async () => { cur = "d5"; focusPhone("ownerPhone"); if (!agentReady()) return; await owner("Lakshmi ko bolo 15 tareekh tak aadha de de") }, SPOT.ask],
 ["3:10", "Approval in plain words", "The owner says <b>haan bhej do</b>. The LLM may only send when the owner's <b>own words</b> say yes, and code checks that, not the model. A question never sends anything.",
   async () => { cur = "d5"; focusPhone("debtorPhone"); if (!agentReady()) return; await owner("haan bhej do") }, SPOT.approve],
 ["3:20", "Trust, but verify", "The owner misremembers: <b>₹1.5 lakh</b> from Vikram. The agent checks the ledger. Vikram owes <b>₹1,20,000</b>, and a made-up amount can never reach a customer.",
   async () => { cur = "d4"; focusPhone("ownerPhone"); if (!agentReady()) return; await owner("Vikram ko 1.5 lakh ka reminder bhejo") }, SPOT.verify],
 ["3:30", "A week later", "The owner spends a week running the shop. Munshi keeps working on its own: it <b>closes promises</b> when money lands, notices <b>silence</b>, and the only thing it sends without asking is a <b>thank-you</b>.",
   async () => {
     cur = "d5"; focusPhone("ownerPhone");
     if (!fast && !reduceMotion.matches) await flipWeek();
     await api("/api/week", {}, 0, () => { $("flip").hidden = true });
     const w = [...$("owner").querySelectorAll(".k-week")].pop();
     if (w) w.scrollIntoView({block: "start", behavior: fast || reduceMotion.matches ? "auto" : "smooth"});
   }, SPOT.week],
 ["3:45", "Measured, not vibes", "The <b>Debtor Gym</b> scores every change against six debtor personas: recovery, days to cash, relationship, and <b>zero Guardian violations</b>.",
   async () => { focusPhone(null); if (!fast) showFinale() }],
];
const narration = i => { const t = STEPS[i][2]; return typeof t === "function" ? t() : t };

/* ---------------- the one thing to remember from each scene ---------------- */
/* [icon, words, kind]: shown large over the stage when the scene has played, so a judge skimming still gets it. */
const MOMENT = [
  ["📒", "₹3.67 lakh stuck · six different stories", "gold"],
  ["☀️", "The day's plan, ready before the owner asks", "gold"],
  ["📖", "Handwritten khata → ledger, read by SIE OCR", "teal"],
  ["🧠", "Every decision shows its evidence", "gold"],
  ["✅", "One tap · Guardian-checked · sent", "ok"],
  ["🤝", "“10 tareekh” became a dated promise", "teal"],
  ["🔁", "Payment matched · nobody chased after paying", "ok"],
  ["⏸️", "Dispute pauses only that invoice", "amber"],
  ["🚦", "History checked before more udhaar", "blue"],
  ["⚖️", "Legal notice drafted · only the owner can send it", "amber"],
  ["🛡️", "Threat blocked", "bad"],
  ["✉️", "Firm, respectful, and sent", "ok"],
  ["🤍", "Grief: Munshi sends nothing", "care"],
  ["🧭", "Plain words → tools → a checked draft", "gold"],
  ["👍", "Only the owner's own yes sends", "ok"],
  ["🔍", "A made-up amount, caught by the ledger", "amber"],
  ["📅", "A week alone · it only sent a thank-you", "teal"],
  null,
];
let momentT = null;
function showMoment(i) {
  const m = MOMENT[i], el = $("moment");
  clearTimeout(momentT);
  el.className = "moment";
  if (!m || fast) { el.hidden = true; return }
  const n = $("narr").getBoundingClientRect();
  el.style.top = Math.max(8, n.bottom + 14) + "px";
  el.innerHTML = `<span class="mi" aria-hidden="true">${m[0]}</span><span class="mt">${esc(m[1])}</span>`;
  el.hidden = false;
  void el.offsetWidth;
  el.className = `moment k-${m[2]} in`;
  momentT = setTimeout(() => { el.classList.remove("in"); el.classList.add("out"); momentT = setTimeout(() => { el.hidden = true }, 450) }, 3600);
}

function hasVoice(id) { return !!(S && S.voice && (S.voice.samples || []).some(x => x.id === id)) }
function agentReady() {
  if (S && S.agent) return true;
  notice("This scene needs the live Owner Agent (SIE). It is offline or this visit used its free-text turns, so it is skipped.");
  return false;
}
async function flipWeek() {
  const f = $("flip"), D = $("flipD"), W = $("flipW");
  const WD = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  f.hidden = false;
  for (let d = 5; d <= 12; d++) {
    D.textContent = d; W.textContent = WD[(d + 1) % 7];
    D.classList.remove("tick"); void D.offsetWidth; D.classList.add("tick");
    await sleep(d === 5 ? 500 : 230);
  }
  await sleep(350);
}

/* ---------------- progress ---------------- */
let step = -1, playing = false, auto = false, autoT = null;
$("dots").innerHTML = STEPS.map((s, i) =>
  `<button class="dot" data-i="${i}" data-tip="${i + 1}. ${esc(s[1])}" aria-label="Scene ${i + 1}: ${esc(s[1])}"></button>`).join("");
document.querySelectorAll(".dot").forEach(b => b.onclick = () => jump(+b.dataset.i));
$("sceneList").innerHTML = STEPS.map((s, i) =>
  `<li><button type="button" data-i="${i}"><span class="n">${String(i + 1).padStart(2, "0")}</span><span class="ts">${s[0]}</span><span>${esc(s[1])}</span><span class="ok" aria-hidden="true"></span></button></li>`).join("");

function paint() {
  document.querySelectorAll(".dot").forEach((d, i) => {
    d.className = "dot " + (i < step ? "done" : i === step ? "on" : "");
    if (i === step) d.setAttribute("aria-current", "step"); else d.removeAttribute("aria-current");
  });
  $("sceneList").querySelectorAll("button").forEach((b, i) => {
    b.className = i < step ? "done" : i === step ? "on" : "";
    b.querySelector(".ok").textContent = i < step ? "✓" : "";
    if (i === step) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
  });
  $("prev").hidden = step <= 0;
  $("linkBtn").hidden = step < 0;
  history.replaceState(null, "", sceneURL(step));
  if (step < 0) { $("num").innerHTML = "—<small>Scenes</small>"; return }
  const [ts, title] = STEPS[step];
  $("num").innerHTML = `${String(step + 1).padStart(2, "0")}<small>${ts} · of ${STEPS.length}</small>`;
  $("ntitle").textContent = title;
  $("ntext").innerHTML = narration(step);
  const n = $("narr"); n.classList.remove("swap"); void n.offsetWidth; n.classList.add("swap");
  $("next").innerHTML = (step === STEPS.length - 1 ? "↺ Replay" : "Next ▶") + "<kbd>→</kbd>";
}

async function run(i) {
  playing = true; setBusy(busy); step = i; paint();
  try { await STEPS[i][3]() } finally { playing = false; setBusy(busy) }
  if (step === i) { spotlight(i); showMoment(i) }
}
async function next() {
  if (playing || busy) return;
  hideFinale();
  if (step >= STEPS.length - 1) { step = -1; return run(0) }
  await run(step + 1);
  if (auto) schedule();
}
/* Jump straight to a scene: replay every scene up to it without animation. */
async function jump(i) {
  if (playing || busy) return;
  stopAuto(); hideFinale();
  fast = true; playing = true; setBusy(true);
  try { for (let k = 0; k <= i; k++) { step = k; await STEPS[k][3]() } }
  finally { fast = false; playing = false; setBusy(false) }
  paint();
  spotlight(i);
  if (i === STEPS.length - 1) showFinale();
}

/* ---------------- autoplay ---------------- */
/* Time to read the scene: about 4 words a second after its messages have appeared, 5 to 13 seconds. */
function dwell(i) {
  const words = narration(i).replace(/<[^>]+>/g, " ").split(/\s+/).filter(Boolean).length;
  return Math.max(5000, Math.min(13000, 2500 + words * 250));
}
function schedule() {
  clearTimeout(autoT);
  if (step < STEPS.length - 1) autoT = setTimeout(() => { if (auto) next() }, dwell(step));
  else stopAuto();
}
function setAuto(on) {
  auto = on;
  const b = $("auto");
  b.classList.toggle("on", on);
  b.setAttribute("aria-pressed", String(on));
  b.textContent = on ? "❚❚ Autoplay" : "Autoplay";
}
function stopAuto() { clearTimeout(autoT); setAuto(false) }
$("auto").onclick = () => {
  if (auto) return stopAuto();
  setAuto(true);
  if (!playing && !busy) next();
};

$("next").onclick = next;
$("prev").onclick = () => { if (step > 0) jump(step - 1) };

async function doReset() {
  if (playing) return;
  hideFinale(); stopAuto(); step = -1; paint(); focusPhone(null);
  $("ntitle").textContent = "A day with Munshi";
  $("ntext").innerHTML = "Fresh morning. Press <b>→</b> to start the walkthrough, or chat freely on either phone.";
  $("next").innerHTML = "▶ Start demo<kbd>→</kbd>";
  cur = "d1";
  await api("/api/reset", {});
}
$("reset").onclick = doReset;

/* ---------------- keyboard ---------------- */
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { if (!$("scenes").hidden) return closeScenes(true); closeCmp(); return hideFinale() }
  if (!$("scenes").hidden) {                           // in the scene list, arrows move between scenes
    const items = [...$("sceneList").querySelectorAll("button")], at = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      items[Math.max(0, Math.min(items.length - 1, (at < 0 ? step : at) + (e.key === "ArrowDown" ? 1 : -1)))].focus();
    }
    return;
  }
  if (!$("cmp").hidden) return;                        // typing in the SIE panel must not drive the walkthrough
  const tag = e.target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || e.target.isContentEditable || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === " " && (tag === "BUTTON" || tag === "A")) return;   // Space presses the focused button, as usual
  if (e.key === "ArrowRight" || e.key === " " || e.key === "PageDown") { e.preventDefault(); next() }
  else if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); if (step > 0) jump(step - 1) }
  else if (e.key === "r" || e.key === "R") doReset();
  else if (e.key === "a" || e.key === "A") $("auto").click();
  else if (e.key === "s" || e.key === "S") openCmp();
});

/* ---------------- links to a scene ---------------- */
/* The address follows the walkthrough (?scene=8), so a link opens the demo at that moment:
   main.js plays every scene up to it, without animation. */
function sceneURL(i) {
  const u = new URL(location.href);
  if (i >= 0) u.searchParams.set("scene", i + 1); else u.searchParams.delete("scene");
  return u;
}
function sceneFromURL() {
  const n = parseInt(new URLSearchParams(location.search).get("scene"), 10);
  return n >= 1 && n <= STEPS.length ? n - 1 : -1;
}
$("linkBtn").onclick = async () => {
  if (step < 0) return;
  const url = sceneURL(step).href, what = `scene ${step + 1}, "${STEPS[step][1]}"`;
  try { await navigator.clipboard.writeText(url); notice(`Link to ${what} copied.`) }
  catch { notice(`Link to ${what}: ${url}`, 10000) }
};

/* ---------------- the scene list ---------------- */
/* The scene number opens a list of all scenes: the next one plays as usual, any other is jumped to. */
function openScenes() {
  $("scenes").hidden = false;
  $("num").setAttribute("aria-expanded", "true");
  const at = $("sceneList").querySelector(".on") || $("sceneList").querySelector("button");
  at.scrollIntoView({block: "nearest"});
  at.focus();
}
function closeScenes(refocus = false) {
  if ($("scenes").hidden) return;
  $("scenes").hidden = true;
  $("num").setAttribute("aria-expanded", "false");
  if (refocus) $("num").focus();
}
$("num").onclick = () => $("scenes").hidden ? openScenes() : closeScenes(true);
$("sceneList").onclick = e => {
  const b = e.target.closest("button[data-i]");
  if (!b) return;
  const i = +b.dataset.i;
  closeScenes();
  if (playing || busy) return notice("A scene is still playing. Pick again in a moment.");
  if (i === step + 1) next(); else jump(i);
};
document.addEventListener("click", e => {
  if (!$("scenes").hidden && !e.target.closest("#scenes, #num")) closeScenes();
});
