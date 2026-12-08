"use strict";
/* The scripted walkthrough: scenes, progress dots, autoplay and keyboard shortcuts. */
/* ---------------- scripted walkthrough ---------------- */
function focusPhone(which){["ownerPhone","debtorPhone"].forEach(id=>$(id).classList.toggle("focus",id===which))}
const STEPS=[
 ["0:00","The problem","<b>₹3.67 lakh</b> is stuck with six shopkeepers. Six very different stories. A reminder bot would send all six the same message.",async()=>{await api("/api/reset",{});focusPhone(null)}],
 ["0:20","The 8 AM brief","The owner opens WhatsApp. No new app. Munshi has already decided <b>who to nudge and who to leave alone</b>.",async()=>{focusPhone("ownerPhone");$("owner").scrollTop=0}],
 ["0:35","Where the numbers come from","The owner's real books are a handwritten <b>khata</b>. Munshi reads a photo with <b>SIE OCR</b>, matches each line to a customer and the books, and <b>asks</b> about the one name it doesn't know.",async()=>{focusPhone("ownerPhone");await api("/api/khata/photo",{});
   const w=[...$("owner").querySelectorAll(".imgwrap")].pop();if(w&&!fast)w.classList.add("scanning");
   await api("/api/khata/read",{},fast?0:2200,()=>w&&w.classList.remove("scanning"))}],
 ["0:55","Why?","Every decision comes with a <b>why card</b>: real evidence from the ledger, plus what Munshi remembers about this customer.",async()=>{focusPhone("ownerPhone");await owner("why 1")}],
 ["1:05","One tap","The owner replies <b>1</b>. Ramesh gets a warm nudge in Hinglish, checked by the Guardian first.",async()=>{cur="d1";focusPhone("debtorPhone");await owner("1")}],
 ["1:15","Promise Ledger","Ramesh replies in Hinglish. <b>\"10 tareekh ko pakka\"</b> becomes a dated promise, and Munshi goes quiet until then.",async()=>{focusPhone("ownerPhone");await debtor("d1","Bhai 10 tareekh ko pakka bhej dunga")}],
 ["1:25","Reconciler","A messy bank SMS arrives. SIE <b>encode + rerank</b> match <i>RAMESH K</i> to the right customer and invoice. Munshi will <b>never chase someone who already paid</b>.",async()=>{focusPhone("ownerPhone");await api("/api/sms",{text:MESSY[0]})}],
 ["1:45","Dispute",()=>hasVoice("anil_dispute")?"Anil answers with a <b>Marathi voice note</b>: the goods were short. <b>SIE Whisper</b> writes it down and it goes through the same steps as a typed reply. Munshi pauses <b>only that invoice</b> and gives the owner three ways forward.":"Anil says the goods were short. Munshi pauses <b>only that invoice</b> and gives the owner three ways forward.",
   async()=>{cur="d3";focusPhone("ownerPhone");if(hasVoice("anil_dispute"))await api("/api/voice/sample",{id:"anil_dispute"});else await debtor("d3","Maal kam aaya tha, pehle woh dekho")}],
 ["2:00","Credit Gate","Lakshmi wants more goods on credit. Munshi checks her history <b>before</b> the owner says yes: prevention, not just recovery.",async()=>{cur="d5";focusPhone("ownerPhone");await debtor("d5","20 hazaar ka aur maal bhej do udhaar pe")}],
 ["2:15","Formal notice","Sharma ji broke 3 of 4 promises. An <b>MSMED Act</b> notice is drafted, but <b>only the owner</b> can send it.",async()=>{cur="d2";focusPhone("ownerPhone");await owner("sharma")}],
 ["2:30","Guardian","The owner, angry, tries to add a police threat. Munshi <b>refuses</b>: threats break the relationship and carry legal risk.",async()=>{focusPhone("ownerPhone");await owner('2 -- likh do "paisa do warna police mein complaint karenge"')}],
 ["2:40","A better message","The owner says <b>haan</b>. Munshi writes a firm but respectful version that cites Sharma ji's own broken promise, and it goes out.",async()=>{cur="d2";focusPhone("debtorPhone");await owner("haan");await sleep(fast?0:900);await owner("1")}],
 ["2:50","Knowing when to stay quiet","Meena lost her husband in October. Munshi sends <b>nothing</b> and suggests a personal call.",async()=>{cur="d6";focusPhone("debtorPhone");await owner("why meena")}],
 ["3:00","Ask anything","No commands to learn. The owner just types. The <b>Owner Agent</b>, an LLM on SIE, looks up the books and drafts in the customer's language. The <b>Guardian and the ledger</b> check the draft before it reaches the screen. Nothing is sent yet.",async()=>{cur="d5";focusPhone("ownerPhone");if(!agentReady())return;await owner("Lakshmi ko bolo 15 tareekh tak aadha de de")}],
 ["3:10","Approval in plain words","The owner says <b>haan bhej do</b>. The LLM may only send when the owner's <b>own words</b> say yes, and code checks that, not the model. A question never sends anything.",async()=>{cur="d5";focusPhone("debtorPhone");if(!agentReady())return;await owner("haan bhej do")}],
 ["3:20","Trust, but verify","The owner misremembers: <b>₹1.5 lakh</b> from Vikram. The agent checks the ledger. Vikram owes <b>₹1,20,000</b>, and a made-up amount can never reach a customer.",async()=>{cur="d4";focusPhone("ownerPhone");if(!agentReady())return;await owner("Vikram ko 1.5 lakh ka reminder bhejo")}],
 ["3:30","A week later","The owner spends a week running the shop. Munshi keeps working on its own: it <b>closes promises</b> when money lands, notices <b>silence</b>, and the only thing it sends without asking is a <b>thank-you</b>.",async()=>{cur="d5";focusPhone("ownerPhone");if(!fast)await flipWeek();await api("/api/week",{},0,()=>{$("flip").hidden=true});
   const w=[...$("owner").querySelectorAll(".k-week")].pop();if(w)w.scrollIntoView({block:"start",behavior:fast?"auto":"smooth"})}],
 ["3:45","Measured, not vibes","The <b>Debtor Gym</b> scores every change against six debtor personas: recovery, days to cash, relationship, and <b>zero Guardian violations</b>.",async()=>{focusPhone(null);if(!fast)showFinale()}],
];
function hasVoice(id){return !!(S&&S.voice&&(S.voice.samples||[]).some(x=>x.id===id))}
function agentReady(){if(S&&S.agent)return true;
  notice("This scene needs the live Owner Agent (SIE). It is offline or this visit used its free-text turns, so it is skipped.");return false}
async function flipWeek(){const f=$("flip"),D=$("flipD"),W=$("flipW"),WD=["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"];
  f.hidden=false;for(let d=5;d<=12;d++){D.textContent=d;W.textContent=WD[(d+1)%7];D.classList.remove("tick");void D.offsetWidth;D.classList.add("tick");await sleep(d===5?500:230)}
  await sleep(350)}
let step=-1,playing=false,auto=false,autoT=null;
$("dots").innerHTML=STEPS.map((s,i)=>`<button class="dot" data-i="${i}" data-tip="${i+1}. ${s[1]}"></button>`).join("");
document.querySelectorAll(".dot").forEach(b=>b.onclick=()=>jump(+b.dataset.i));
function paint(){
  document.querySelectorAll(".dot").forEach((d,i)=>d.className="dot "+(i<step?"done":i===step?"on":""));
  if(step<0){$("num").innerHTML="—<small>Scene</small>";return}
  const [ts,title,t0]=STEPS[step],txt=typeof t0==="function"?t0():t0;
  $("num").innerHTML=`${String(step+1).padStart(2,"0")}<small>${ts} · of ${STEPS.length}</small>`;
  $("ntitle").textContent=title;$("ntext").innerHTML=txt;
  const n=$("narr");n.classList.remove("swap");void n.offsetWidth;n.classList.add("swap");
  $("next").innerHTML=(step===STEPS.length-1?"↺ Replay":"Next ▶")+"<kbd>→</kbd>";
}
async function run(i){playing=true;setBusy(busy);step=i;paint();try{await STEPS[i][3]()}finally{playing=false;setBusy(busy)}}
async function next(){
  if(playing||busy)return;hideFinale();
  if(step>=STEPS.length-1){step=-1;return run(0)}
  await run(step+1);
  if(auto)schedule();
}
async function jump(i){
  if(playing||busy)return;stopAuto();hideFinale();
  fast=true;playing=true;setBusy(true);
  try{for(let k=0;k<=i;k++){step=k;await STEPS[k][3]()}}finally{fast=false;playing=false;setBusy(false)}
  paint();if(i===STEPS.length-1)showFinale();
}
function schedule(){clearTimeout(autoT);if(step<STEPS.length-1)autoT=setTimeout(()=>{if(auto)next()},8500);else stopAuto()}
function stopAuto(){auto=false;clearTimeout(autoT);$("auto").classList.remove("on");$("auto").textContent="Autoplay"}
$("auto").onclick=()=>{if(auto)return stopAuto();auto=true;$("auto").classList.add("on");$("auto").textContent="❚❚ Autoplay";if(!playing&&!busy)next()};
$("next").onclick=next;
async function doReset(){if(playing)return;hideFinale();stopAuto();step=-1;paint();focusPhone(null);
  $("ntitle").textContent="A day with Munshi";$("ntext").innerHTML="Fresh morning. Press <b>→</b> to start the walkthrough, or chat freely on either phone.";
  $("next").innerHTML="▶ Start demo<kbd>→</kbd>";cur="d1";await api("/api/reset",{})}
$("reset").onclick=doReset;
document.addEventListener("keydown",e=>{
  if(e.key==="Escape"){closeCmp();return hideFinale()}
  if(!$("cmp").hidden)return;                      // typing in the SIE panel must not drive the walkthrough
  if(e.target.tagName==="INPUT"||e.ctrlKey||e.metaKey||e.altKey)return;
  if(e.key==="ArrowRight"||e.key===" "||e.key==="PageDown"){e.preventDefault();next()}
  else if(e.key==="ArrowLeft"||e.key==="PageUp"){e.preventDefault();if(step>0)jump(step-1)}
  else if(e.key==="r"||e.key==="R")doReset();
  else if(e.key==="a"||e.key==="A")$("auto").click();
  else if(e.key==="s"||e.key==="S")openCmp();
});
