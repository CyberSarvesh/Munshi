"use strict";
/* Talking to the server, and the inputs that do: owner and debtor chat, voice notes, bank SMS. */

const OFFLINE_MSG = "Can't reach Munshi's server. On free hosting it may be waking up: try again in a few seconds.";

/* Calls the server, stores the new state and redraws. Returns true when the state was updated.
   An error never wipes the screen: the last good state stays. */
async function api(path, payload, minMs = 0, beforeRender = null) {
  setBusy(true);
  chainStart();
  let j;
  try {
    const req = fetch(path, {
      method: payload === undefined ? "GET" : "POST",
      headers: {"Content-Type": "application/json"},
      body: payload === undefined ? undefined : JSON.stringify(payload),
    }).then(r => r.json()).finally(chainAnswered); // a host's HTML error page (502, 503) fails here too
    [j] = await Promise.all([req, sleep(minMs)]);
  } catch (e) {
    console.error(e);
    setBusy(false);
    chainEnd(false);
    notice(OFFLINE_MSG, 6000);
    return false;
  }
  if (!j || j.error) {                           // e.g. 503 busy, or a message that is too long
    setBusy(false);
    chainEnd(false);
    notice(j && (j.message || j.error) || "Server error");
    return false;
  }
  S = j;
  if (beforeRender) beforeRender();
  await render();
  setBusy(false);
  chainEnd();
  return true;
}

function setBusy(b) {
  busy = b;
  $("next").disabled = b || playing;
  $("prev").disabled = b || playing;
  $("agentsCard").classList.toggle("working", b);
  document.querySelectorAll(".send").forEach(x => { x.disabled = b });
}

const owner = t => api("/api/owner", {text: t});
const debtor = (id, t) => { cur = id; return api("/api/debtor", {debtor_id: id, text: t}) };

/* Send what was typed. While Munshi is still working, keep the text so nothing typed is lost. */
function sendFrom(input, send) {
  const t = input.value.trim();
  if (!t) return;
  if (busy) return notice("Munshi is still working on the last message. Send again in a moment.");
  input.value = "";
  send(t);
}
$("ownerForm").onsubmit = e => { e.preventDefault(); sendFrom($("ownerIn"), owner) };
$("dForm").onsubmit = e => { e.preventDefault(); sendFrom($("dIn"), t => debtor(cur, t)) };

/* ---------------- voice notes (debtor side) ---------------- */
const DEBTOR_PH = "Reply as the debtor (any language)…";
let rec = null, recT = null;
async function toggleRec() {
  if (rec) { rec.stop(); return }
  if (busy) return;
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({audio: true}) }
  catch { return notice("Microphone permission is needed for a voice note.") }
  const type = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "";
  const chunks = [], r = new MediaRecorder(stream, type ? {mimeType: type} : {});
  const t0 = Date.now(), who = cur;
  rec = r;
  r.ondataavailable = e => { if (e.data.size) chunks.push(e.data) };
  r.onstop = async () => {
    clearInterval(recT);
    stream.getTracks().forEach(t => t.stop());
    rec = null;
    const mic = $("dMic");
    mic.classList.remove("rec"); mic.textContent = "🎤"; mic.setAttribute("aria-label", "Record a voice note");
    $("dIn").placeholder = DEBTOR_PH;
    const blob = new Blob(chunks, {type: r.mimeType || "audio/webm"});
    if (Date.now() - t0 < 700 || !blob.size) return notice("Hold on a little longer: that voice note was empty.");
    const fmt = /ogg/.test(blob.type) ? "ogg" : /mp4/.test(blob.type) ? "mp4" : "webm";
    setBusy(true);
    chainStart();
    try {
      const res = await fetch(`/api/voice?debtor=${encodeURIComponent(who)}&fmt=${fmt}`, {method: "POST", body: blob});
      const j = await res.json();
      chainAnswered();
      if (j.error) { setBusy(false); chainEnd(false); return notice(j.message || j.error) }
      S = j;
    } catch (e) { setBusy(false); chainEnd(false); return notice("Could not send the voice note.") }
    await render();
    setBusy(false);
    chainEnd();
  };
  r.start();
  const mic = $("dMic");
  mic.classList.add("rec"); mic.textContent = "■"; mic.setAttribute("aria-label", "Stop and send the voice note");
  recT = setInterval(() => {
    const s = Math.round((Date.now() - t0) / 1000);
    $("dIn").placeholder = `Recording… ${s}s (tap ■ to send)`;
    if (s >= 30) r.stop();
  }, 250);
}
$("dMic").onclick = toggleRec;

/* ---------------- bank SMS ---------------- */
$("smsForm").onsubmit = e => { e.preventDefault(); if (!busy) api("/api/sms", {text: $("smsIn").value}) };
const MESSY = [
  "UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 10-12-2026",
  "A/c XX4521 credited INR 5,000 UPI Ref 6612 from VPA laxmi.iyer@okaxis",
  "Rs.10,000.00 credited to a/c XX4521 by NEFT-IYER STORES-CHN on 06-12-26",
  "INR 30,000.00 credited to A/c XX4521 on 06-12-26 by IMPS from SHARMA TRADERS",
  "Your a/c is debited Rs 2,500 for electricity bill",
];
let mi = 0;
$("smsAlt").onclick = () => { mi = (mi + 1) % MESSY.length; $("smsIn").value = MESSY[mi] };
