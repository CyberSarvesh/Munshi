"use strict";
/* Talking to the server, and the inputs that do: owner and debtor chat, voice notes, bank SMS. */
/* ---------------- API ---------------- */
async function api(path,payload,minMs=0,beforeRender=null){
  setBusy(true);
  try{
    const req=fetch(path,{method:payload===undefined?"GET":"POST",headers:{"Content-Type":"application/json"},body:payload===undefined?undefined:JSON.stringify(payload)}).then(r=>r.json());
    const [j]=await Promise.all([req,sleep(minMs)]);
    if(!j||j.error){setBusy(false);notice(j&&(j.message||j.error)||"Server error");return}   // e.g. 503 busy: keep the last good state
    S=j;
  }catch(e){console.error(e);setBusy(false);return}
  if(beforeRender)beforeRender();
  await render();setBusy(false);
}
function setBusy(b){busy=b;$("next").disabled=b||playing;$("agentsCard").classList.toggle("working",b)}
const owner=t=>api("/api/owner",{text:t});
const debtor=(id,t)=>{cur=id;return api("/api/debtor",{debtor_id:id,text:t})};
$("ownerForm").onsubmit=e=>{e.preventDefault();const t=$("ownerIn").value.trim();$("ownerIn").value="";if(t)owner(t)};
/* ---------------- voice notes (debtor side) ---------------- */
let rec=null,recT=null;
async function toggleRec(){
  if(rec){rec.stop();return}
  if(busy)return;
  let stream;try{stream=await navigator.mediaDevices.getUserMedia({audio:true})}catch{return notice("Microphone permission is needed for a voice note.")}
  const type=MediaRecorder.isTypeSupported("audio/webm;codecs=opus")?"audio/webm;codecs=opus":"";
  const chunks=[],r=new MediaRecorder(stream,type?{mimeType:type}:{});rec=r;const t0=Date.now(),who=cur;
  r.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
  r.onstop=async()=>{clearInterval(recT);stream.getTracks().forEach(t=>t.stop());rec=null;
    $("dMic").classList.remove("rec");$("dMic").textContent="🎤";$("dIn").placeholder="Reply as the debtor (any language)…";
    const blob=new Blob(chunks,{type:r.mimeType||"audio/webm"});if(Date.now()-t0<700||!blob.size)return notice("Hold on a little longer: that voice note was empty.");
    const fmt=/ogg/.test(blob.type)?"ogg":/mp4/.test(blob.type)?"mp4":"webm";
    setBusy(true);
    try{const res=await fetch(`/api/voice?debtor=${encodeURIComponent(who)}&fmt=${fmt}`,{method:"POST",body:blob});const j=await res.json();
      if(j.error){setBusy(false);return notice(j.message||j.error)}S=j}catch(e){setBusy(false);return notice("Could not send the voice note.")}
    await render();setBusy(false)};
  r.start();$("dMic").classList.add("rec");$("dMic").textContent="■";
  recT=setInterval(()=>{const s=Math.round((Date.now()-t0)/1000);$("dIn").placeholder=`Recording… ${s}s (tap ■ to send)`;if(s>=30)r.stop()},250)}
$("dMic").onclick=toggleRec;
$("dForm").onsubmit=e=>{e.preventDefault();const t=$("dIn").value.trim();$("dIn").value="";if(t)debtor(cur,t)};
$("smsForm").onsubmit=e=>{e.preventDefault();api("/api/sms",{text:$("smsIn").value})};
const MESSY=["UPI/CR/412345/RAMESH K/HDFC Rs 42000.00 credited on 10-12-2026","A/c XX4521 credited INR 5,000 UPI Ref 6612 from VPA laxmi.iyer@okaxis","Rs.10,000.00 credited to a/c XX4521 by NEFT-IYER STORES-CHN on 06-12-26","INR 30,000.00 credited to A/c XX4521 on 06-12-26 by IMPS from SHARMA TRADERS","Your a/c is debited Rs 2,500 for electricity bill"];
let mi=0;$("smsAlt").onclick=()=>{mi=(mi+1)%MESSY.length;$("smsIn").value=MESSY[mi]};
