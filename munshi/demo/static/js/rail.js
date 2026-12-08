"use strict";
/* Right rail: agents at work, live log (SSE), ledger and the Debtor Gym card. */
/* ---------------- right rail ---------------- */
const AGENTS=[
 ["own","🧭","Owner Agent","SIE LLM · plans with tools"],
 ["read","📖","Reader","SIE OCR · khata photos"],
 ["neg","💬","Negotiator","SIE score · zero-shot intent"],
 ["prom","🤝","Promise Ledger","Hinglish dates → promises"],
 ["rec","🔁","Reconciler","SIE encode + rerank"],
 ["str","🧠","Strategist","SIE memory recall"],
 ["grd","🛡️","Guardian","Checks every draft"],
 ["gate","🚦","Credit Gate","History before new credit"],
];
const PREFIX={autopilot:"str",reader:"read",intent:"neg",action:"neg",negotiator:"neg",ledger:"prom",reconciler:"rec",strategist:"str",brief:"str",guardian:"grd",credit_gate:"gate",agent:"own"};
const NAME={own:"Owner Agent",read:"Reader",neg:"Negotiator",prom:"Promise Ledger",rec:"Reconciler",str:"Strategist",grd:"Guardian",gate:"Credit Gate"};
$("agents").innerHTML=AGENTS.map(([id,ic,n,s])=>`<div class="ag" id="ag-${id}" title="${n}: ${s}"><div class="ic">${ic}</div><div><b>${n}</b><small>${s}</small></div></div>`).join("");
/* The raw log shows its last lines; "Full log" opens all of it. */
$("logMore").onclick=()=>{const l=$("log"),open=l.classList.toggle("open");
  $("logMore").setAttribute("aria-expanded",String(open));$("logMore").textContent=open?"Less ▴":"Full log ▾";l.scrollTop=1e9};
const agTimers={};
function light(id,cls){const e=$("ag-"+id);if(!e)return;e.classList.remove("act","ok","blk");void e.offsetWidth;e.classList.add(cls);clearTimeout(agTimers[id]);agTimers[id]=setTimeout(()=>e.classList.remove("act","ok","blk"),fast?600:3200)}
function traceRow(line,isNew){
  const [p,...rest]=line.split(" -> "),id=PREFIX[p.trim()],txt=rest.join(" → ").replace(/_/g," ");
  const cls=/\[.*'/.test(txt)||p==="error"?"bad":/^ok|ok$|kept|=>/.test(txt)?"good":"";
  return `<div class="${isNew?"new":""}"><span class="a">${id?NAME[id]:p}</span><span class="${cls}">${esc(txt)}</span></div>`;
}
function lightFor(line,delay){const [p,...r]=line.split(" -> "),id=PREFIX[p.trim()];if(!id)return;const t=r.join("");
  const cls=id==="grd"?(t.startsWith("ok")||t.includes(", ok")?"ok":"blk"):"act";
  setTimeout(()=>light(id,cls),delay);chainAdd(id,cls);
  $("lastAct").textContent=NAME[id]+" just ran"}
const OPS={encode:"encode",score:"rerank",classify:"zero-shot classify",extract:"extract",ocr:"OCR"};
const fmtMs=ms=>ms>=1000?(ms/1000).toFixed(1)+" s":ms+" ms";
function sieRow(e){
  const where=e.mode!=="live"?"local fallback":e.cached?`cached (${fmtMs(e.ms)} at warm-up)`:fmtMs(e.ms);
  return `<div class="new sie"><span class="a s">SIE</span><span>${OPS[e.op]||e.op} · ${esc(String(e.model).split("/").pop())} · ${e.n} item${e.n===1?"":"s"} · ${where}</span></div>`;
}
function logAdd(html){const l=$("log");l.insertAdjacentHTML("beforeend",html);while(l.children.length>60)l.firstElementChild.remove();l.scrollTop=1e9}
let streamGuard=false;
function connectStream(){
  const es=new EventSource("/api/events");
  es.onmessage=ev=>{let e;try{e=JSON.parse(ev.data)}catch{return}
    if(e.kind==="sie"){logAdd(sieRow(e));chainSie(e);const p=$("sie");p.classList.remove("blip");void p.offsetWidth;p.classList.add("blip")}
    else if(e.kind==="trace"&&e.n>traceSeen){traceSeen=e.n;logAdd(traceRow(e.line,true));lightFor(e.line,0);
      if(/^guardian -> (ok|formal, owner_approved, ok)/.test(e.line))streamGuard=true}};
}
function renderSide(){
  // agents + log
  if(S.trace_n<traceSeen){$("log").innerHTML="";traceSeen=0}
  const newCount=Math.max(0,Math.min(S.trace_n-traceSeen,S.trace.length));
  const fresh=S.trace.slice(S.trace.length-newCount);
  if(!$("log").children.length)$("log").innerHTML=S.trace.slice(0,S.trace.length-newCount).map(l=>traceRow(l,false)).join("");
  $("log").insertAdjacentHTML("beforeend",fresh.map(l=>traceRow(l,true)).join(""));$("log").scrollTop=1e9;
  traceSeen=Math.max(traceSeen,S.trace_n);
  fresh.forEach((l,i)=>lightFor(l,fast?0:i*260));
  const guardOk=streamGuard||fresh.some(l=>/^guardian -> (ok|formal, owner_approved, ok)/.test(l));streamGuard=false;
  // ledger
  const tot=S.total_owed;
  if(lastTotal!==null&&tot!==lastTotal){const dlt=tot-lastTotal;$("delta").innerHTML=`<span class="delta ${dlt<0?"down":"up"}">${dlt<0?"−":"+"}${inr(Math.abs(dlt))}</span>`;tween($("owed"),lastTotal,tot);$("ledgerCard").classList.remove("flash");void $("ledgerCard").offsetWidth;$("ledgerCard").classList.add("flash")}
  else if(lastTotal===null||tot===lastTotal){$("owed").textContent=inr(tot);if(lastTotal===null)$("delta").innerHTML=""}
  lastTotal=tot;
  $("nShops").textContent=S.debtors.length;
  const max=Math.max(...S.debtors.map(d=>d.owed),1);
  $("ledger").innerHTML=S.debtors.map(d=>{const st=d.status==="settled";const t=st?"settled":d.tone;
    return `<button type="button" class="row" data-id="${d.id}" aria-label="${esc(d.name)}, ${d.owed?"owes "+inr(d.owed):"paid in full"}, ${t}: open chat"><span class="nm">${esc(d.name)}<small>${esc(d.city)}</small></span><span class="tone t-${t}">${t}</span><span class="amt ${d.owed?"":"zero"}">${d.owed?inr(d.owed):"Paid ✓"}</span><span class="bar"><i style="width:${d.owed/max*100}%;background:${color(d.id)}"></i></span></button>`}).join("");
  document.querySelectorAll(".row").forEach(r=>r.onclick=()=>{cur=r.dataset.id;showTab("customer");render()});
  renderGym();
  return guardOk;
}
function tween(el,a,b){const t0=performance.now(),D=fast||reduceMotion.matches?1:1100;(function f(t){const k=Math.min(1,(t-t0)/D),e=1-Math.pow(1-k,3);el.textContent=inr(a+(b-a)*e);if(k<1)requestAnimationFrame(f)})(t0)}
const PERSONA={honest_late:"Honest but late",excuser:"Chronic excuser",disputer:"Disputer",ghost:"Ghost",partial:"Partial payer",hardship:"Hardship case"};
let gymDrawn=false;
function renderGym(){
  const g=S.gym;if(g.state!=="done"){gymDrawn=false;$("gym").innerHTML=g.state==="error"?`<span class="err">Gym error: ${esc(g.error)}</span>`:'<span class="spin"></span>Running the 30-day simulation…';return}
  if(gymDrawn)return;gymDrawn=true;
  const pct=x=>Math.round(x*100)+"%";
  $("gym").innerHTML=`<div class="tiles">
   <div class="tile"><div class="v good">${pct(g.recovery)}</div><div class="k">recovered in 30 days</div></div>
   <div class="tile"><div class="v">${g.days_to_cash==null?"n/a":g.days_to_cash.toFixed(1)}</div><div class="k">days to cash</div></div>
   <div class="tile"><div class="v ${g.violations?"bad":"good"}">${g.violations}</div><div class="k">Guardian violations</div></div>
   <div class="tile"><div class="v">${g.relationship.toFixed(2)}</div><div class="k">relationship score</div></div>
   <div class="tile"><div class="v">${pct(g.intent)}</div><div class="k">intent accuracy</div></div>
   <div class="tile"><div class="v">${pct(g.recon)}</div><div class="k">SMS reconciliation</div></div></div>
   ${g.baseline?(()=>{const b=g.baseline;return `<div class="vs"><div class="r"><span>Same personas, 30 days</span><span>Munshi</span><span>Reminder bot</span></div>
    <div class="r"><span>Money recovered</span><span class="me">${pct(g.recovery)}</span><span>${pct(b.recovery)}</span></div>
    <div class="r"><span>Messages sent</span><span class="me">${g.sent}</span><span class="bot">${b.sent}</span></div>
    <div class="r"><span>…to someone grieving or disputing</span><span class="me">${g.sensitive}</span><span class="bot">${b.sensitive}</span></div>
    <div class="r"><span>Relationship score</span><span class="me">${g.relationship.toFixed(2)}</span><span class="bot">${b.relationship.toFixed(2)}</span></div></div>`})():""}
   <div class="pers">${Object.entries(g.personas||{}).map(([id,p])=>{const tot=p.owed||1;   // what this persona owed on day 1 (from the server)
    return `<div class="per" title="${p.nudges} nudges · sentiment ${p.sentiment.toFixed(2)}"><span>${PERSONA[p.kind]||p.kind}</span><span class="pb"><i style="width:${Math.min(100,p.paid/tot*100)}%"></i></span><span>${p.paid?inr(p.paid):p.nudges?"–":"left alone"}</span></div>`}).join("")}</div>
   <div class="fine">Scripted debtor personas with hidden ground truth; owner simulated. The disputer, ghost and hardship case are <i>meant</i> to get no pressure.</div>`;
}
