"use strict";
/* Boot: load the state (waiting for a sleeping server to wake up), then listen to the live log. */

document.addEventListener("load", e => {                 // a khata photo finished loading: keep the chat at the bottom
  if (e.target.tagName === "IMG") { const c = e.target.closest(".chat"); if (c) c.scrollTop = c.scrollHeight }
}, true);
new Image().src = "/samples/khata_page.png";             // preload, so scene 3 shows the photo at once

async function boot() {
  fast = true;
  for (let tries = 0; ; tries++) {
    try {
      const r = await fetch("/api/state");
      const j = await r.json();
      if (j && !j.error) { S = j; break }
    } catch (e) { /* not up yet */ }
    if (tries === 0) notice("Waking up Munshi's server… on free hosting this can take up to a minute.", 0);
    await sleep(Math.min(8000, 2000 + tries * 1000));
  }
  clearNotice();
  await render();
  fast = false;
  setBusy(false);
  connectStream();
  const want = sceneFromURL();                         // opened from a link to a scene
  if (want >= 0) await jump(want);
}
boot();

/* The Gym runs in the background on the server: look for its result until it is done. */
setInterval(async () => {
  if (!S || S.gym.state !== "running" || busy) return;
  try { const j = await (await fetch("/api/state")).json(); S.gym = j.gym; renderGym() } catch { }
}, 3000);
