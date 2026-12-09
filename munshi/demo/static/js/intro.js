"use strict";
/* The title card: what Munshi is, in five seconds, before the walkthrough.
   Shown on a fresh visit only; a link to a scene (?scene=N) goes straight to the demo. */

(function () {
  const el = $("intro");
  if (!el) return;
  if (sceneFromURL() >= 0) { el.remove(); return }
  el.hidden = false;
  document.body.classList.add("intro-open");

  let closing = false;
  function close(then) {
    if (closing) return;
    closing = true;
    el.classList.add("out");
    document.body.classList.remove("intro-open");
    setTimeout(() => { el.remove(); if (then) then() }, reduceMotion.matches ? 0 : 520);
  }

  async function start() {
    const b = $("introGo");
    if (!S || busy) {                                    // the server may still be waking up
      b.disabled = true;
      b.innerHTML = '<span class="spin"></span>Waking up Munshi…';
      while (!S || busy) await sleep(300);
    }
    close(() => next());
  }
  function explore() { close(() => $("ownerIn").focus({preventScroll: true})) }

  $("introGo").onclick = start;
  $("introSkip").onclick = explore;

  /* Capture phase: the walkthrough's own keys must not fire behind the card. */
  window.addEventListener("keydown", function onKey(e) {
    if (closing || !document.body.contains(el)) return window.removeEventListener("keydown", onKey, true);
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); explore() }
    else if (e.key === "ArrowRight" || e.key === "Enter" || (e.key === " " && e.target.tagName !== "BUTTON")) {
      e.preventDefault(); e.stopPropagation(); start();
    }
  }, true);

  /* Count the numbers up once the card is in. */
  if (!reduceMotion.matches) el.querySelectorAll("[data-count]").forEach((n, i) => {
    const to = parseFloat(n.dataset.count), dec = (n.dataset.count.split(".")[1] || "").length;
    const t0 = performance.now() + 500 + i * 120, dur = 1100;
    n.textContent = (0).toFixed(dec);
    (function f(t) {
      const k = Math.max(0, Math.min(1, (t - t0) / dur)), e = 1 - Math.pow(1 - k, 3);
      n.textContent = (to * e).toFixed(dec);
      if (k < 1) requestAnimationFrame(f);
    })(performance.now());
  });
})();
