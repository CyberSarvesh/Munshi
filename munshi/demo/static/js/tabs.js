"use strict";
/* Phones and narrow windows: one panel at a time (Owner · Customer · Agents & ledger) instead of a very long page.
   On wide screens the tabs are hidden and every panel shows, so nothing here changes anything there. */

const narrow = matchMedia("(max-width:1000px)");
const TAB_OF = {owner: "ownerPhone", customer: "debtorPhone", rail: "rail"};
let tab = "owner";

function showTab(name) {
  if (!TAB_OF[name]) return;
  tab = name;
  document.querySelector("main").dataset.tab = name;
  document.querySelectorAll("#tabs button").forEach(b => {
    const on = b.dataset.tab === name;
    b.setAttribute("aria-pressed", String(on));
    if (on) b.classList.remove("new");
  });
  if (!narrow.matches) return;
  // the tab bar sticks to the top: if the page is scrolled past the panels, go back to the panel's start
  const main = document.querySelector("main"), bar = $("tabs");
  const top = main.getBoundingClientRect().top - bar.offsetHeight;
  if (top < 0) window.scrollBy({top, behavior: fast || reduceMotion.matches ? "auto" : "smooth"});
}
/* Something new arrived in a panel that is not shown: put a dot on its tab. */
function tabNew(name) {
  if (!narrow.matches || name === tab) return;
  document.querySelector(`#tabs button[data-tab="${name}"]`)?.classList.add("new");
}
document.querySelectorAll("#tabs button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
