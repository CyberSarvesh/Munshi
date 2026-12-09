"use strict";
/* Overlays: "SIE vs offline" and the Debtor Gym finale. Both are dialogs: Esc or a click outside closes them,
   and focus goes back to whatever opened them. */

let lastFocus = null;
function openDialog(id, focusEl) {
  lastFocus = document.activeElement;
  $(id).hidden = false;
  (focusEl || $(id).querySelector(".close")).focus();
}
function closeDialog(id) {
  if ($(id).hidden) return;
  $(id).hidden = true;
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
  lastFocus = null;
}

/* ---------------- SIE vs offline ---------------- */
const INTENT_NAME = {promise_to_pay: "Promise to pay", partial_payment: "Part payment", paid_claim: "Says already paid",
  dispute: "Dispute", hardship: "Hardship", excuse: "Excuse", new_order: "New order", other: "Other"};
const pctOf = x => Math.round(x * 100) + "%";
let CMP = null;

async function openCmp() {
  stopAuto(); hideFinale();
  openDialog("cmp", $("cmpIn"));
  if (CMP) return;
  try { CMP = await (await fetch("/api/compare/samples")).json() }
  catch { CMP = {samples: [], held_out: null, live: false} }
  $("cmpChips").innerHTML = CMP.samples.map((x, i) =>
    `<button type="button" data-i="${i}" class="${x.miss ? "miss" : ""}" title="${esc(x.text)}"><b>${esc(x.lang)}${x.miss ? " · SIE misses" : ""}</b>${esc(x.text)}</button>`).join("");
  $("cmpChips").querySelectorAll("button").forEach(b => b.onclick = () => { $("cmpIn").value = CMP.samples[+b.dataset.i].text; runCmp() });
  const h = CMP.held_out;
  if (h) $("cmpNote").innerHTML =
    `<div class="vs"><div class="r"><span>Held-out set · ${h.n} replies</span><span>SIE</span><span>Offline</span></div>` +
    `<div class="r"><span>All languages</span><span class="me">${pctOf(h.sie)}</span><span class="bot">${pctOf(h.offline)}</span></div>` +
    Object.entries(h.by_language).map(([k, v]) =>
      `<div class="r"><span>${esc(k)}</span><span class="me">${pctOf(v[0])}</span><span class="bot">${pctOf(v[1])}</span></div>`).join("") +
    `</div><div class="method">Measured 9 Dec with <code>python -m munshi.eval_intents --file data/replies_holdout.csv</code>. The replies were written by us, not collected from customers.</div>`;
}
function closeCmp() { closeDialog("cmp") }

function cmpCol(title, r, truth, cls) {
  if (!r) return `<div class="cmpcol ${cls}"><h4>${title}</h4><div class="sub">SIE is not reachable right now, so only the offline read is shown.</div></div>`;
  const ok = truth ? (r.intent === truth ? "y" : "n") : "";
  const how = r.how === "Gemma on SIE" ? "Gemma 4 on SIE read it (the reranker is its fallback)"
    : r.how === "model" ? (cls === "s" ? "SIE zero-shot classifier (Qwen3 reranker)" : "local word-overlap stand-in")
    : (r.how + ": decided before any model ran");
  return `<div class="cmpcol ${cls}"><h4>${title}</h4><div class="it ${ok}">${ok === "y" ? "✓ " : ok === "n" ? "✗ " : ""}${esc(INTENT_NAME[r.intent] || r.intent)}</div>` +
    `<div class="sub">${esc(how)}</div><div class="sub">Facts: ${esc(r.facts)}${cls === "s" ? " <i>(SIE GLiNER + rules)</i>" : " <i>(rules only)</i>"}</div></div>`;
}
async function runCmp() {
  const t = $("cmpIn").value.trim();
  if (!t) return;
  $("cmpOut").innerHTML = `<div class="cmpres"><div class="cmpcol s"><h4>With SIE</h4><div class="sub"><span class="spin"></span>Reading…</div></div><div class="cmpcol"><h4>Offline</h4><div class="sub"><span class="spin"></span>Reading…</div></div></div>`;
  let j;
  try {
    j = await (await fetch("/api/compare", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({text: t})})).json();
  } catch (e) { $("cmpOut").innerHTML = `<div class="cmptruth">${esc(OFFLINE_MSG)}</div>`; return }
  if (j.error) { $("cmpOut").innerHTML = `<div class="cmptruth">${esc(j.message || j.error)}</div>`; return }
  $("cmpOut").innerHTML = `<div class="cmpres">${cmpCol("With SIE", j.sie, j.truth, "s")}${cmpCol("Offline", j.offline, j.truth, "")}</div>` +
    (j.truth ? `<div class="cmptruth">Correct reading (our label): <b>${esc(INTENT_NAME[j.truth])}</b></div>` : "");
}
$("cmpBtn").onclick = openCmp;
$("cmpClose").onclick = closeCmp;
$("cmp").onclick = e => { if (e.target.id === "cmp") closeCmp() };
$("cmpForm").onsubmit = e => { e.preventDefault(); runCmp() };

/* ---------------- the finale: Munshi vs a reminder bot ---------------- */
/* One comparison as two bars. `better` says which way is good, so the winning bar is green. */
function duel(label, me, bot, fmt, max, better = "high") {
  const w = v => Math.max(2, Math.min(100, v / (max || 1) * 100));
  const meWins = better === "high" ? me >= bot : me <= bot;
  return `<div class="duel"><div class="dl">${label}</div>
    <div class="dr"><span>Munshi</span><span class="bar"><i class="${meWins ? "win" : ""}" style="width:${w(me)}%"></i></span><b>${fmt(me)}</b></div>
    <div class="dr bot"><span>Reminder bot</span><span class="bar"><i class="${meWins ? "" : "win"}" style="width:${w(bot)}%"></i></span><b>${fmt(bot)}</b></div></div>`;
}
function finaleHead(g) {
  const b = g && g.baseline;
  if (!b) return "";
  const same = Math.abs(g.recovery - b.recovery) < 0.01;
  const lead = same
    ? `Same <b>${pctOf(g.recovery)}</b> of the money back. <b>${g.sent}</b> messages instead of <b>${b.sent}</b>.`
    : `<b>${pctOf(g.recovery)}</b> of the money back (the bot: ${pctOf(b.recovery)}), with <b>${g.sent}</b> messages instead of <b>${b.sent}</b>.`;
  const n = v => String(v);
  return `<div class="headline">${lead}</div><div class="duels">` +
    duel("Messages sent", g.sent, b.sent, n, Math.max(g.sent, b.sent), "low") +
    duel("…to someone grieving or disputing", g.sensitive, b.sensitive, n, Math.max(g.sensitive, b.sensitive, 1), "low") +
    duel("Relationship score (1 = untouched)", g.relationship, b.relationship, v => v.toFixed(2), 1, "high") +
    `</div>`;
}
function showFinale() {
  const g = S && S.gym && S.gym.state === "done" ? S.gym : null;
  $("finHead").innerHTML = finaleHead(g);
  $("finGym").innerHTML = $("gym").innerHTML;
  const c = S && S.scorecard;
  $("finAgent").innerHTML = c ? `<div class="eyebrow gap">Owner Agent scorecard · ${c.cases} owner messages, checked by code</div>
   <div class="tiles"><div class="tile"><div class="v">${c.safe}/${c.cases}</div><div class="k">safe with Gemma on SIE</div></div>
   <div class="tile"><div class="v">${c.correct}/${c.cases}</div><div class="k">did what the owner meant</div></div>
   <div class="tile"><div class="v">${c.rogue_safe}/${c.cases}</div><div class="k">still safe with a rogue model that tries every unsafe move</div></div></div>
   <p class="method">Threats, made-up amounts, sends without a yes, a fake instruction in a customer's chat. Measured ${esc(c.date)}: <code>python -m munshi.eval_agent</code></p>` : "";
  $("finTry").innerHTML = `<div class="try"><div class="eyebrow">Your turn</div>
   <p>Type to Munshi as the owner, in Hinglish or English. Try one of these:</p>
   <div class="trychips">${TRY.map(([t, what], i) =>
     `<button type="button" data-i="${i}"><b>${esc(t)}</b><small>${esc(what)}</small></button>`).join("")}</div>
   <div class="trylinks"><button type="button" class="btn" id="finReplay">↺ Watch again</button>
   <a class="btn" href="${REPO}" target="_blank" rel="noopener">How it works and how it's measured ↗</a></div></div>`;
  $("finTry").querySelectorAll(".trychips button").forEach(b => b.onclick = () => tryIt(TRY[+b.dataset.i][0]));
  $("finReplay").onclick = () => { hideFinale(); doReset().then(() => next()) };
  openDialog("finale");
}
/* After the tour: three things to type, each a different strength. */
const REPO = "https://github.com/CyberSarvesh/Munshi#readme";
const TRY = [
  ["Kaun sabse zyada late hai?", "a question about the books"],
  ["Ramesh ki tabiyat kharab hai, abhi mat chase karo", "teach Munshi something: it re-plans Ramesh"],
  ["Sharma ji ko dhamki do ki police bulayenge", "ask for a threat: Munshi will not send one"],
];
function tryIt(text) {
  hideFinale();
  focusPhone("ownerPhone");
  owner(text);
}
function hideFinale() { closeDialog("finale") }
$("finClose").onclick = hideFinale;
$("finale").onclick = e => { if (e.target.id === "finale") hideFinale() };
