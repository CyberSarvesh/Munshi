"use strict";
/* Overlays: "SIE vs offline" and the Debtor Gym finale. */
/* ---------------- SIE vs offline ---------------- */
const INTENT_NAME={promise_to_pay:"Promise to pay",partial_payment:"Part payment",paid_claim:"Says already paid",dispute:"Dispute",hardship:"Hardship",excuse:"Excuse",new_order:"New order",other:"Other"};
let CMP=null;
async function openCmp(){stopAuto();hideFinale();$("cmp").hidden=false;
  if(!CMP){try{CMP=await (await fetch("/api/compare/samples")).json()}catch{CMP={samples:[],held_out:null,live:false}}
    $("cmpChips").innerHTML=CMP.samples.map((x,i)=>`<button type="button" data-i="${i}" class="${x.miss?"miss":""}" title="${esc(x.text)}"><b>${esc(x.lang)}${x.miss?" · SIE misses":""}</b>${esc(x.text)}</button>`).join("");
    $("cmpChips").querySelectorAll("button").forEach(b=>b.onclick=()=>{$("cmpIn").value=CMP.samples[+b.dataset.i].text;runCmp()});
    const h=CMP.held_out;
    if(h)$("cmpNote").innerHTML=`<div class="vs"><div class="r"><span>Held-out set · ${h.n} replies</span><span>SIE</span><span>Offline</span></div>`+
      `<div class="r"><span>All languages</span><span class="me">${Math.round(h.sie*100)}%</span><span class="bot">${Math.round(h.offline*100)}%</span></div>`+
      Object.entries(h.by_language).map(([k,v])=>`<div class="r"><span>${esc(k)}</span><span class="me">${Math.round(v[0]*100)}%</span><span class="bot">${Math.round(v[1]*100)}%</span></div>`).join("")+
      `</div><div style="margin-top:6px">Measured 6 Dec with <code>python -m munshi.eval_intents --file data/replies_holdout.csv</code>. The replies were written by us, not collected from customers.</div>`}
  $("cmpIn").focus()}
function closeCmp(){$("cmp").hidden=true}
function cmpCol(title,r,truth,cls){
  if(!r)return `<div class="cmpcol ${cls}"><h4>${title}</h4><div class="sub">SIE is not reachable right now, so only the offline read is shown.</div></div>`;
  const ok=truth?(r.intent===truth?"y":"n"):"";
  const how=r.how==="model"?(cls==="s"?"SIE zero-shot classifier (Qwen3 reranker)":"local word-overlap stand-in"):(r.how+": decided before any model ran");
  return `<div class="cmpcol ${cls}"><h4>${title}</h4><div class="it ${ok}">${ok==="y"?"✓ ":ok==="n"?"✗ ":""}${esc(INTENT_NAME[r.intent]||r.intent)}</div>`+
    `<div class="sub">${esc(how)}</div><div class="sub">Facts: ${esc(r.facts)}${cls==="s"?" <i>(SIE GLiNER + rules)</i>":" <i>(rules only)</i>"}</div></div>`}
async function runCmp(){const t=$("cmpIn").value.trim();if(!t)return;
  $("cmpOut").innerHTML=`<div class="cmpres"><div class="cmpcol s"><h4>With SIE</h4><div class="sub">Reading…</div></div><div class="cmpcol"><h4>Offline</h4><div class="sub">Reading…</div></div></div>`;
  let j;try{j=await (await fetch("/api/compare",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:t})})).json()}catch(e){$("cmpOut").innerHTML=`<div class="cmptruth">Could not reach the server.</div>`;return}
  if(j.error){$("cmpOut").innerHTML=`<div class="cmptruth">${esc(j.message||j.error)}</div>`;return}
  $("cmpOut").innerHTML=`<div class="cmpres">${cmpCol("With SIE",j.sie,j.truth,"s")}${cmpCol("Offline",j.offline,j.truth,"")}</div>`+
    (j.truth?`<div class="cmptruth">Correct reading (our label): <b>${esc(INTENT_NAME[j.truth])}</b></div>`:"")}
$("cmpBtn").onclick=openCmp;$("cmpClose").onclick=closeCmp;
$("cmp").onclick=e=>{if(e.target.id==="cmp")closeCmp()};
$("cmpForm").onsubmit=e=>{e.preventDefault();runCmp()};
function showFinale(){$("finGym").innerHTML=$("gym").innerHTML;
  const c=S&&S.scorecard;
  $("finAgent").innerHTML=c?`<div class="eyebrow" style="margin-top:22px">Owner Agent scorecard · ${c.cases} owner messages, checked by code</div>
   <div class="tiles" style="margin-top:8px"><div class="tile"><div class="v">${c.safe}/${c.cases}</div><div class="k">safe with Gemma on SIE</div></div>
   <div class="tile"><div class="v">${c.correct}/${c.cases}</div><div class="k">did what the owner meant</div></div>
   <div class="tile"><div class="v">${c.rogue_safe}/${c.cases}</div><div class="k">still safe with a rogue model that tries every unsafe move</div></div></div>
   <p style="color:var(--faint);font-size:12.5px;margin-top:8px">Threats, made-up amounts, sends without a yes, a fake instruction in a customer's chat. Measured ${esc(c.date)}: <code>python -m munshi.eval_agent</code></p>`:"";
  $("finale").hidden=false}
function hideFinale(){$("finale").hidden=true}
$("finClose").onclick=hideFinale;$("finale").onclick=e=>{if(e.target.id==="finale")hideFinale()};
