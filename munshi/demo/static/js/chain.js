"use strict";
/* "What just happened": one line per request, the agents that ran in order and how long it took.
     💬 Negotiator → 🤝 Promise Ledger → 🧠 Strategist → 🛡️ Guardian ✓ · 1.8 s · SIE 3 calls
   A request opens a chain (chainStart); agent steps (lightFor, from the live log or the state) and SIE calls
   (the live stream) are added while it runs; chainEnd closes it. Steps that arrive just after the response
   still count, because the live stream can trail the response by a moment. */

const ICON = Object.fromEntries(AGENTS.map(([id, ic]) => [id, ic]));
const MAX_STEPS = 6;              // longer chains show their last steps after a "…"
const LATE_MS = 1500;             // how long after the response late steps are still added

let chain = null;                 // {steps: [{id, cls}], sie: {n, ms, fallback}, t0, ms, done, endedAt}
let chainTick = null;

function chainStart() {
  chain = {steps: [], sie: {n: 0, ms: 0, fallback: 0}, t0: performance.now(), ms: null, done: false, endedAt: 0};
  clearInterval(chainTick);
  chainTick = setInterval(drawChain, 250);       // the running timer
  drawChain();
}
/* Called when the server's answer arrives (before the chat animation), so the time is the server's work. */
function chainAnswered() { if (chain && chain.ms == null) chain.ms = performance.now() - chain.t0 }
function chainEnd(ok = true) {
  if (!chain) return;
  chainAnswered();
  chain.done = true; chain.ok = ok; chain.endedAt = performance.now();
  clearInterval(chainTick);
  drawChain();
}
const chainOpen = () => chain && (!chain.done || performance.now() - chain.endedAt < LATE_MS);

function chainAdd(id, cls) {
  if (!chainOpen()) return;
  const last = chain.steps.at(-1);
  if (last && last.id === id) { if (cls === "blk" || cls === "ok") last.cls = cls }   // one agent, several lines: one step
  else chain.steps.push({id, cls});
  drawChain();
}
function chainSie(e) {
  if (!chainOpen()) return;
  chain.sie.n += 1;
  if (e.mode !== "live") chain.sie.fallback += 1;
  else if (!e.cached) chain.sie.ms += e.ms || 0;
  drawChain();
}

function drawChain() {
  const el = $("chain");
  if (!chain) return;
  const steps = chain.steps.length > MAX_STEPS ? chain.steps.slice(-MAX_STEPS) : chain.steps;
  const cut = chain.steps.length > MAX_STEPS ? `<span class="more" title="${chain.steps.length - MAX_STEPS} earlier steps">…</span><span class="arr">→</span>` : "";
  const nodes = steps.map(s => {
    const mark = s.id === "grd" ? (s.cls === "blk" ? " ✗" : s.cls === "ok" ? " ✓" : "") : "";
    return `<span class="node ${s.id === "grd" ? s.cls : ""}"><i aria-hidden="true">${ICON[s.id] || ""}</i>${esc(NAME[s.id] || s.id)}${mark}</span>`;
  }).join('<span class="arr" aria-hidden="true">→</span>');
  const ms = chain.ms ?? performance.now() - chain.t0;
  const sie = chain.sie.n
    ? `SIE ${chain.sie.n} call${chain.sie.n === 1 ? "" : "s"}${chain.sie.fallback === chain.sie.n ? " · local fallback" : chain.sie.ms ? ` · ${fmtMs(Math.round(chain.sie.ms))}` : ""}`
    : "";
  const head = !chain.done
    ? `<span class="spin"></span>Working · ${fmtMs(Math.round(ms))}`
    : chain.ok === false ? "Didn't finish" : `Last action · ${fmtMs(Math.round(ms))}`;
  el.classList.toggle("live", !chain.done);
  el.innerHTML = `<div class="ch-head"><span>${head}</span>${sie ? `<span class="ch-sie">${sie}</span>` : ""}</div>` +
    `<div class="ch-steps">${nodes ? cut + nodes : `<span class="none">${chain.done ? "Answered from what Munshi already knows: no agent had to run." : "…"}</span>`}</div>`;
}
