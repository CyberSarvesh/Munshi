"use strict";
/* Boot: load the state, then listen to the live log. */
/* ---------------- boot ---------------- */
document.addEventListener("load",e=>{if(e.target.tagName==="IMG"){const c=e.target.closest(".chat");if(c)c.scrollTop=c.scrollHeight}},true);
new Image().src="/samples/khata_page.png";
(async()=>{fast=true;await api("/api/state");fast=false;connectStream()})();
setInterval(async()=>{if(S&&S.gym.state==="running"&&!busy){try{const j=await (await fetch("/api/state")).json();S.gym=j.gym;renderGym()}catch{}}},3000);
