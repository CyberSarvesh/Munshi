"use strict";
/* The two phones: message formatting, bubbles, staggered reveal, contacts and quick-reply chips. */
/* ---------------- message formatting ---------------- */
function inline(s){return esc(s).replace(/ -&gt; /g," → ").replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/(^|[\s(])\*(.+?)\*(?=$|[\s.,!?)])/g,"$1<b>$2</b>").replace(/(^|\s)_(.+?)_(?=\s|$|[.,!?])/g,"$1<em>$2</em>")}
function body(text){
  return text.split("\n").map(line=>{
    if(!line.trim())return '<div class="sp"></div>';
    const d=line.match(/^_(.+)_$/s);if(d)return `<div class="draft">${inline(d[1])}</div>`;
    if(line.startsWith("🧠"))return `<div class="mem">${inline(line)}</div>`;
    if(line.startsWith("✓"))return `<div class="l okl">${inline(line)}</div>`;
    if(line.startsWith("❓"))return `<div class="l ql">${inline(line)}</div>`;
    const b=line.match(/^\s*-\s+(.*)$/);if(b)return `<div class="bul">${inline(b[1])}</div>`;
    if(/^\s{2,}/.test(line))return `<div class="l ind">${inline(line.trim())}</div>`;
    return `<div class="l">${inline(line)}</div>`;
  }).join("");
}
function kind(t){
  if(t.startsWith("📖"))return["reader","Reader · khata photo"];
  if(t.startsWith("📅"))return["week","Autopilot · a week with no taps"];
  if(t.includes("🛑"))return["blocked","Guardian · blocked"];
  if(t.includes("Paisa aaya"))return["money","Reconciler · payment matched"];
  if(t.includes("🚦"))return["gate","Credit Gate"];
  if(t.includes("**Dispute"))return["dispute","Negotiator · dispute detected"];
  if(t.startsWith("🤝"))return["promise","Promise Ledger"];
  if(t.startsWith("🕊️"))return["care","Hardship · chasing paused"];
  if(t.includes("Aaj ka Hisaab"))return["brief","8 AM brief"];
  if(t.includes("🔒 **Owner approval"))return["formal","Why card · owner approval needed"];
  if(/^\*\*[^*]+ -- \w+\*\*/.test(t))return["why","Strategist · why card"];
  return[null,null];
}
const ENGINE={sie:"SIE Whisper",saved:"saved SIE transcript",google:"Google Speech (SIE down)"};
function voiceHead(m){const v=m.voice;
  return `<div class="vn">🎤 Voice note${v.src?` <audio controls preload="none" src="${esc(v.src)}"></audio>`:""}</div>`+
    (v.engine?`<div class="heard">Munshi heard (${esc(ENGINE[v.engine]||v.engine)}):</div>`:"")}
function isBrief(m){return S&&S.voice&&S.voice.brief&&m.who!=="owner"&&/^\*Aaj ka Hisaab\*/.test(m.text)}
let briefAudio=null;
async function sayBrief(btn){
  if(briefAudio&&!briefAudio.paused){briefAudio.pause();btn.classList.remove("on");btn.textContent="▶ Suno · Hindi voice note";return}
  btn.textContent="… loading";
  try{const r=await fetch("/api/voice/brief");if(!r.ok){const j=await r.json().catch(()=>({}));throw new Error(j.message||"no voice")}
    briefAudio=new Audio(URL.createObjectURL(await r.blob()));briefAudio.onended=()=>{btn.classList.remove("on");btn.textContent="▶ Suno · Hindi voice note"};
    await briefAudio.play();btn.classList.add("on");btn.textContent="❚❚ Bol raha hoon…"}
  catch(e){btn.textContent="▶ Suno · Hindi voice note";notice(e.message||"Could not play the brief")}}
function bubble(m,mine,isNew,prevMine){
  const [k,label]=mine?[null,null]:kind(m.text);
  const ticks=mine&&m.who!=="owner"||m.who==="owner"?'<span class="tk">✓✓</span>':"";
  return `<div class="b ${mine?"out":"in"} ${k?"k-"+k:""} ${isNew?"new":""} ${prevMine!==mine?"gap":""}">${label?`<span class="tag">${label}</span>`:""}${m.image?`<div class="imgwrap"><img class="img" src="${esc(m.image)}" alt="Khata photo"></div>`:""}${m.voice?voiceHead(m):""}${body(m.text)}${isBrief(m)?`<button type="button" class="say" onclick="sayBrief(this)">▶ Suno · Hindi voice note</button>`:""}<span class="meta">${esc(m.time)}${mine?ticks:""}</span></div>`;
}

/* ---------------- chats with staggered reveal ---------------- */
function typingEl(){const e=document.createElement("div");e.className="typing-b";e.innerHTML="<i></i><i></i><i></i>";return e}
function atBottom(el){el.scrollTop=el.scrollHeight}
async function reveal(el,list,from,mineFn,sub,to=list.length){
  // append messages list[from..] one by one; Munshi/debtor messages get a short typing pause
  if(from<list.length)el.querySelector(".empty")?.remove();
  for(let i=from;i<to;i++){
    const m=list[i],mine=mineFn(m),prev=i>0?mineFn(list[i-1]):null;
    if(!fast&&!mine&&i>from-0){const t=typingEl();el.appendChild(t);atBottom(el);if(sub){sub.dataset.prev=sub.textContent;sub.textContent="typing…";sub.classList.add("typing")}
      await sleep(Math.min(1100,380+m.text.length*2.2));t.remove();if(sub){sub.textContent=sub.dataset.prev;sub.classList.remove("typing")}}
    el.insertAdjacentHTML("beforeend",bubble(m,mine,!fast,prev));atBottom(el);
    if(!fast)await sleep(140);
  }
}
function full(el,list,mineFn,empty){
  el.innerHTML='<div class="day">Today</div>'+(list.length?list.map((m,i)=>bubble(m,mineFn(m),false,i?mineFn(list[i-1]):null)).join(""):empty||"");
  atBottom(el);
}
const ownerMine=m=>m.who==="owner",debtMine=m=>m.who==="business";

function emptyFor(d){
  const first=d.name.split(" ")[0];
  if(d.status==="settled")return `<div class="empty"><span class="e">✅</span><b>${esc(first)} has paid in full.</b><br>No reminders will ever go out.</div>`;
  if(d.tone==="pause")return `<div class="empty"><span class="e">🤐</span><b>Munshi is staying quiet with ${esc(first)}.</b><br>No automated messages. The owner gets a nudge to call personally instead.</div>`;
  if(d.tone==="escalate")return `<div class="empty"><span class="e">📞</span><b>Owner's call.</b><br>${esc(first)} has gone silent on a big amount. Munshi won't keep pinging; it asks the owner to decide.</div>`;
  return `<div class="empty"><span class="e">💬</span>No messages yet.<br>Approve a draft in the owner's chat and it lands here.</div>`;
}

let renderQ=Promise.resolve();
function render(){renderQ=renderQ.then(doRender).catch(e=>console.error(e));return renderQ}
async function doRender(){
  if(!S)return;
  $("clock1").textContent=$("clock2").textContent=(S.day?S.day.replace(/^\w+ /,"").replace(/^0/,"")+" · ":"")+(S.owner_chat.at(-1)?.time||"8:00 AM").replace(/ [AP]M/,"");
  // SIE badge
  const sie=$("sie");sie.className="pill "+(S.sie==="live"?"live":S.sie==="fallback"?"fallback":"");
  sie.innerHTML="<i></i>"+(S.sie==="live"?"SIE live":S.sie==="fallback"?"SIE unreachable · local fallback":"SIE offline · local fallback");
  if(S.owner_chat.length<seen.owner){lastTotal=null;$("delta").innerHTML=""}   // a reset: no stale ledger delta
  const guardOk=renderSide();
  // a message the owner just sent to a debtor? follow it to that debtor's phone
  let flyTo=null;
  for(const d of S.debtors){const l=S.debtor_chats[d.id],s=seen.debtor[d.id]??0;if(l.length>s&&l.at(-1).who==="business")flyTo=d.id}
  if(flyTo&&!fast)cur=flyTo;
  // owner chat
  const oc=S.owner_chat,od=$("owner"),ownerFrom=seen.owner;
  const ownerFull=oc.length<seen.owner||!od.children.length;
  if(ownerFull)full(od,oc,ownerMine);
  seen.owner=oc.length;
  // something new where it is not shown (phones: another tab)
  if(!ownerFull&&oc.slice(ownerFrom).some(m=>m.who!=="owner"))tabNew("owner");
  if(S.debtors.some(x=>S.debtor_chats[x.id].length>(seen.debtor[x.id]??0)))tabNew("customer");
  // debtor chats: unread badges for others
  for(const d of S.debtors){const n=S.debtor_chats[d.id].length,s=seen.debtor[d.id]??0;if(n<s){seen.debtor[d.id]=0;unread[d.id]=0}if(d.id!==cur&&n>(seen.debtor[d.id]??0)){unread[d.id]=n-(seen.debtor[d.id]??0)}}
  renderContacts();
  const d=S.debtors.find(x=>x.id===cur),dl=S.debtor_chats[cur],dc=$("dchat");
  $("dAv").textContent=initials(d.name);$("dAv").style.background=color(d.id);
  $("dName").textContent=`${d.name} · ${d.shop}`;
  $("dSub").textContent=`${d.city} · ${LANG[d.language]||d.language} · owes ${inr(d.owed)}`;
  const debtFrom=seen.debtor[cur]??0;
  const debtFull=shownCur!==cur||dl.length<debtFrom||!dc.children.length||!dl.length;
  let debtPending=!debtFull;
  if(debtFull&&!(flyTo===cur&&!fast&&shownCur!==cur&&dl.length)){full(dc,dl,debtMine,emptyFor(d));shownCur=cur}
  else if(shownCur!==cur){full(dc,dl.slice(0,debtFrom),debtMine,emptyFor(d));shownCur=cur;debtPending=true}
  seen.debtor[cur]=dl.length;unread[cur]=0;
  renderChips();
  const sub=$("ownerSub");
  if(flyTo===cur&&!fast&&!ownerFull&&debtPending){
    // owner's reply -> the approved draft flies across -> it lands in the debtor chat -> Munshi confirms
    let split=ownerFrom;while(split<oc.length&&oc[split].who==="owner")split++;
    await reveal(od,oc,ownerFrom,ownerMine,sub,split);
    const drafts=od.querySelectorAll(".draft"),src=drafts.length?drafts[drafts.length-1]:od.lastElementChild;
    if(src&&dl.length>debtFrom)await fly(src,dc,dl.at(-1).text,guardOk);
    await reveal(dc,dl,debtFrom,debtMine,null);
    await reveal(od,oc,split,ownerMine,sub);
  }else{
    await Promise.all([ownerFull?null:reveal(od,oc,ownerFrom,ownerMine,sub),debtPending?reveal(dc,dl,debtFrom,debtMine,$("dSub")):null]);
  }
}
async function fly(src,dst,text,stamp){
  if(reduceMotion.matches)return;                 // the message still appears; it just does not fly
  if(!src.offsetParent||!dst.offsetParent)return;  // one phone is on another tab
  const a=src.getBoundingClientRect(),b=dst.getBoundingClientRect();
  const el=document.createElement("div");el.className="flight";
  el.innerHTML=(stamp?'<span class="stamp">🛡️ Guardian checked</span>':"")+body(text);
  const w=Math.min(Math.max(a.width,240),b.width*.82);el.style.width=w+"px";
  el.style.left=Math.max(8,Math.min(a.left,innerWidth-w-8))+"px";el.style.top=Math.max(8,a.top)+"px";
  document.body.appendChild(el);
  const r=el.getBoundingClientRect(),tx=b.right-w-22-r.left,ty=b.bottom-r.height-14-r.top;
  const anim=el.animate([{transform:"translate(0,0) scale(1)",opacity:.9},
    {transform:`translate(${tx*.5}px,${ty*.5-70}px) scale(1.04)`,opacity:1,offset:.5},
    {transform:`translate(${tx}px,${ty}px) scale(1)`,opacity:1}],{duration:950,easing:"cubic-bezier(.55,0,.25,1)"});
  await Promise.race([anim.finished,sleep(1300)]);  // never let a stalled animation freeze the demo
  el.remove();
}
function ring(d){return d.status==="settled"?"var(--ok)":d.status==="sent"?"var(--wa-acc)":d.tone==="pause"?"#7d6bd6":d.tone==="formal"?"var(--bad)":d.tone==="escalate"?"var(--amber)":"transparent"}
function renderContacts(){
  $("contacts").innerHTML=S.debtors.map(d=>`<button class="ct ${d.id===cur?"on":""}" data-id="${d.id}" title="${esc(d.name)}" aria-label="${esc(d.name)}${unread[d.id]?`, ${unread[d.id]} new`:""}" ${d.id===cur?'aria-current="true"':""}><div class="av" style="background:${color(d.id)};--ring:${ring(d)}">${initials(d.name)}</div>${esc(d.name.split(" ")[0])}${unread[d.id]?`<span class="badge">${unread[d.id]}</span>`:""}</button>`).join("");
  document.querySelectorAll(".ct").forEach(b=>b.onclick=()=>{cur=b.dataset.id;render()});
}
function renderChips(){
  const last=[...S.owner_chat].reverse().find(m=>m.who==="munshi")?.text||"";
  let c=[];
  if(last.includes("Reply **haan**"))c=["haan"];
  else if(last.includes("APPROVE"))c=["APPROVE","PLAN"];
  else if(last.includes("**A** --"))c=["A","B","C"];
  else if(last.includes("Reply **OK**"))c=["OK"];
  else if(last.includes("Reply **1** to send"))c=["1","3"];
  const base=S.chips||[];                      // from the server: open drafts + the agent's next steps
  const all=[...c,...base.filter(x=>!c.includes(x))];
  $("ownerChips").innerHTML=all.map(t=>`<button class="chip ${c.includes(t)?"hot":""}" data-t="${esc(t)}">${esc(t)}</button>`).join("");
  document.querySelectorAll("#ownerChips .chip").forEach(b=>b.onclick=()=>owner(b.dataset.t));
  const r=S.replies.filter(x=>x.debtor_id===cur);
  const vs=(S.voice&&S.voice.samples||[]).filter(x=>x.debtor===cur);
  $("dMic").hidden=!(S.voice&&S.voice.mic&&navigator.mediaDevices&&window.MediaRecorder);
  $("dChips").innerHTML=vs.map(x=>`<button class="chip vchip" data-v="${esc(x.id)}">🎤 Voice note · ${esc(x.label.split(" · ")[1]||"")}</button>`).join("")+
    r.map(x=>`<button class="chip" data-t="${esc(x.text)}">${esc(x.text)}</button>`).join("")||`<span style="color:var(--wa-dim);font-size:12px;padding:5px 2px">Type any reply below: Hinglish, Hindi, Marathi…</span>`;
  document.querySelectorAll("#dChips .chip").forEach(b=>b.onclick=()=>b.dataset.v?api("/api/voice/sample",{id:b.dataset.v}):debtor(cur,b.dataset.t));
}
