"use strict";
/* Shared helpers and page state. Loaded first; every other script uses these globals. */

const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const inr = n => "₹" + Math.round(n).toLocaleString("en-IN");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

/* ---- page state ---- */
let S = null;          // the last state the server sent
let cur = "d1";        // the customer shown on the right phone
let busy = false;      // a request is in flight
let fast = false;      // skip animations (jumping between scenes, first load)
const seen = {owner: 0, debtor: {}}, unread = {};
let traceSeen = 0, shownCur = null, lastTotal = null;

/* ---- customers ---- */
const LANG = {hinglish: "Hinglish", hi: "Hindi", mr: "Marathi", ta: "Tamil", en: "English", gu: "Gujarati"};
const PAL = ["#2e7d6b", "#9a5b2e", "#5d4fa8", "#a33f52", "#2f6fa6", "#7a6a2a"];
const color = id => PAL[(parseInt(id.slice(1)) - 1) % PAL.length];
const initials = n => n.replace(/ ji$/, "").split(/\s+/).map(w => w[0]).join("").slice(0, 2).toUpperCase();

/* ---- a short message at the bottom of the screen ---- */
function notice(msg, ms = 4000) {
  const n = $("srvNote");
  n.textContent = msg;
  n.hidden = false;
  clearTimeout(n._t);
  if (ms) n._t = setTimeout(() => { n.hidden = true }, ms);
}
function clearNotice() { const n = $("srvNote"); clearTimeout(n._t); n.hidden = true }
