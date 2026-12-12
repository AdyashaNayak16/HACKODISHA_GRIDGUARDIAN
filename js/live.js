/* LIVE: FastAPI client, mode switching and saved decisions. The operator key lives in page memory only. */
const L={mode:"sample",key:"",ds:[],res:null,rows:null,busy:false,save:false,pend:null,msg:""};
API.base=GG_CONFIG.apiBase;
const _run=run,_render=render,esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])),
 norm=t=>String(t).replace("T"," ").slice(0,16),arr=x=>Array.isArray(x)?x:x?.rows||x?.readings||x?.items||x?.datasets||[],
 f1=v=>Number.isFinite(v)?v.toFixed(1):"–",sg=v=>Number.isFinite(v)?(v>=0?"+":"−")+Math.abs(v).toFixed(1):"–",
 uuid=()=>crypto.randomUUID?crypto.randomUUID():Date.now()+"-"+Math.random().toString(16).slice(2),
 LEG0=$(".leg").innerHTML,
 LEG1=`<span><i style="background:var(--cyan)"></i>Actual (solid)</span><span><i style="background:var(--amber)"></i>Forecast (dashed)</span><span><i style="background:var(--red)"></i>Scored interval</span>`;

async function api(m,p,b,h){
 const c=new AbortController(),t=setTimeout(()=>c.abort(),30000);
 try{
  const r=await fetch(API.base+GG_CONFIG.apiPath+p,{method:m,signal:c.signal,body:b?JSON.stringify(b):undefined,
   headers:{"X-Operator-Key":L.key,...(b?{"Content-Type":"application/json"}:{}),...h}});
  const j=await r.json().catch(()=>({}));
  if(!r.ok)throw{status:r.status,detail:j.detail};
  return j}
 catch(e){if(e.status)throw e;throw{status:e.name==="AbortError"?"timeout":0}}
 finally{clearTimeout(t)}}

function why(e){
 const d=typeof e.detail==="string"?e.detail:Array.isArray(e.detail)?e.detail.map(x=>x.msg).join("; "):"";
 return e.status===401?"The operator key was not accepted. Enter the current key and press Connect.":
  e.status===404?"Dataset or run not found. Check the dataset and run ID."+(d?" "+d:""):
  e.status===422?"The request was not valid"+(d?": "+d:". Check that the interval is inside the allowed range.")+" Your selection is kept, so fix it and press Run again.":
  e.status===409?"Conflict: "+(d||"this decision or request key does not match what was saved.")+" The saved run was reloaded.":
  e.status===503?"Backend unavailable. Check that FastAPI is running and ready.":
  e.status==="timeout"?"The request timed out. Press Run again to retry with the same request key.":
  "Cannot reach the backend at "+(API.base||location.origin)+". Is FastAPI running?"}

function lockInputs(locked){
 for(const id of ["ds","iv","key","con","run","inj"]) $("#"+id).disabled=locked;
}

async function connect(){
 if(L.busy||L.save||S.busy)return;
 L.key=$("#key").value.trim();$("#err").textContent="";
 if(!L.key){$("#err").textContent="Enter the operator key first.";return}
 L.busy=true;lockInputs(true);$("#status").textContent="Connecting…";
 try{
  L.ds=arr(await api("GET","/datasets"));
  const nm=x=>x==="mt156-v1"?"MT_156 (real model)":x==="campus-demo-v1"?"Campus (synthetic API demo)":x;
  $("#ds").innerHTML=L.ds.map(x=>`<option value="${esc(x.id)}">${esc(nm(x.id))}</option>`).join("")+`<option value="sample">Sample week (offline simulation)</option>`;
  setMode($("#ds").value);L.msg="Connected. "+L.ds.length+" datasets available.";liveRender()}
 catch(e){$("#err").textContent=why(e);$("#status").textContent=""}
 finally{L.busy=false;lockInputs(false);if(L.mode==="sample")$("#inj").disabled=S.inj}}

function setMode(v){
 L.mode=v;L.res=L.rows=L.pend=null;L.msg="";$("#err").textContent="";
 S.inj=false;S.dec={};S.ver=null;S.res=null;
 const sm=v==="sample",d=L.ds.find(x=>x.id===v);
 $("#inj").hidden=$("#vw").hidden=!sm;$("#iv").hidden=sm;$(".leg").innerHTML=sm?LEG0:LEG1;
 if(d){const lo=d.first_analysis_interval,hi=d.last_analysis_interval;
  $("#iv").min=lo??0;if(hi!=null)$("#iv").max=hi;else $("#iv").max=d.interval_count-1;
  $("#iv").value=v==="campus-demo-v1"?3:(lo??0)}
 sm?reset():liveRender()}

async function liveRun(){
 if(L.busy||L.save)return;
 const id=$("#ds").value,iv=Number($("#iv").value);
 if(!L.key){$("#err").textContent="Enter the operator key and press Connect.";return}
 if(!$("#iv").value.trim()||!$("#iv").reportValidity()||!Number.isInteger(iv)){$("#err").textContent="Interval must be a whole number.";return}
 const sig=id+":"+iv;if(!L.pend||L.pend.sig!==sig)L.pend={sig,k:uuid()}; /* same key for retries, new key for a new run */
 L.busy=true;L.res=L.rows=null;$("#err").textContent="";L.msg="Running analysis…";liveRender();
 try{
  const c=await api("POST","/analyses",{dataset_id:id,interval:iv},{"Idempotency-Key":L.pend.k});
  L.msg="Loading report…";liveRender();
  L.res=await api("GET","/analyses/"+c.id);
  if(id==="mt156-v1")L.rows=await api("GET",`/datasets/${id}/readings?offset=${iv}&limit=96`);
  L.pend=null;L.msg="Run saved."}
 catch(e){$("#err").textContent=why(e);L.msg=""}
 L.busy=false;liveRender()}

async function liveDecide(ch){
 if(L.save||L.busy||!L.res)return;L.save=true;$("#err").textContent="";liveRender();
 try{L.res={...L.res,...await api("PUT",`/analyses/${L.res.id}/decision`,{choice:ch})};L.msg="Decision saved."}
 catch(e){$("#err").textContent=why(e);
  if(e.status===409)try{L.res=await api("GET","/analyses/"+L.res.id)}catch{}}
 L.save=false;liveRender()}

function liveRender(){
 const R=L.res,rp=R?.report||{},m=rp.model||{},mt=R?.dataset_id==="mt156-v1",u=mt?"kW":"kWh",
  obs=+(mt?m.actual_kw:m.actual_kwh),exp=+(mt?m.expected_kw:m.expected_kwh),dev=obs-exp,
  sc=Math.abs(Number.isFinite(+m.anomaly_score)?+m.anomaly_score:dev),flag=mt?m.is_anomaly:m.flagged,
  th=mt?"strictly above 44 kW":"25 kWh or more",rec=rp.recommendation,
  rt=typeof rec==="string"?rec:rec?(rec.action||rec.text||JSON.stringify(rec)):"",
  dg=rp.diagnosis,dgt=typeof dg==="string"?dg:dg?.summary||dg?.text||"",
  cur=L.busy?(R?1:0):R?(R.choice?3:2):-1,E=t=>`<div class="empty">${t}</div>`;
 $("#steps").innerHTML=["Run","Report","Decision","Verify (pending)"].map((n,i)=>`<span class="chip ${i<cur?"done":i==cur?"act":""}">${i<cur?"✓ ":""}${n}</span>`).join("");
 $("#status").textContent=L.msg||(R?"Run "+R.id+" loaded.":"Ready. Choose a dataset and interval, then press Run analysis.");
 $("#meta").textContent=R?`${mt?"Meter MT_156, real model on historical readings":"Campus, synthetic API demo"}. Interval ${R.interval}, ${m.timestamp||"timestamp not in report"}. ${mt?"Portugal local time. Each interval is 15 minutes of average power in kW.":"Each interval is one hour of energy in kWh."}`:"No analysis yet.";
 $("#kpi").innerHTML=[["Observed",R?f1(obs)+" "+u:"–","cyan"],["Expected",R?f1(exp)+" "+u:"–","amber"],["Difference",R?sg(dev)+" "+u:"–",R&&flag?"red":""],["Server flag",R?(flag?"Anomaly":"Normal"):"–",R?(flag?"red":"green"):""]].map(k=>`<div class="kpi ${k[2]}"><span>${k[0]}</span><b>${k[1]}</b></div>`).join("");
 let ch=E(R?"A chart is available for MT_156. This campus run compares one hour of energy, shown above.":"No analysis yet.");
 if(R&&mt){
  const mp=new Map(arr(L.rows).map(r=>[norm(r.timestamp),+r.kw])),
   pts=(m.forecast||[]).map((p,i)=>({i,ts:norm(p.timestamp),forecast:+p.expected_kw,actual:mp.get(norm(p.timestamp))})),miss=pts.filter(p=>!Number.isFinite(p.actual)).length;
  if(!pts.length||miss)ch=`<div class="empty" role="alert">Data error: ${pts.length?miss+" of "+pts.length+" forecast timestamps have no matching reading":"the report has no forecast points"}, so the chart is not drawn.</div>`;
  else{ch="";setTimeout(()=>{if(L.res===R)chart($("#chart"),pts,[{k:"forecast",c:"var(--amber)",d:1},{k:"actual",c:"var(--cyan)"}],{dots:new Set([0]),label:"Forecast and actual power in kW for 96 intervals, with the scored interval marked",step:12,lab:i=>pts[i].ts.slice(11)})});
   ch=`<p class="sub">24-hour forecast with historical actuals. The marker shows the one scored interval.</p><div id="chart"></div>`}}
 $("#main").innerHTML=ch;
 $("#alerts").innerHTML=!R?E("No analysis yet."):flag?`<div class="alert high"><span class="badge high">Flagged by server</span><div class="big">${sg(dev)} ${u}</div><div class="sub" style="margin:6px 0 0">Absolute score ${f1(sc)} ${u}. Threshold: absolute deviation ${th}. Observed ${f1(obs)} ${u} against ${f1(exp)} ${u} expected.</div></div>`:E(`Normal. The server did not flag this interval: the deviation of ${f1(Math.abs(dev))} ${u} is not ${th}.`);
 $("#report").innerHTML=!R?E("The report appears here after a run."):`<ul class="tl"><li><b>Diagnosis <span class="badge sim">Sample agent response</span></b><br>${dgt?esc(dgt):"No diagnosis in this report."}</li><li><b>Evidence interval</b><br>Interval ${esc(R.interval)}${m.timestamp?", "+esc(m.timestamp):""}</li><li><b>Model source</b><br>${esc(rp.provider||m.source||rp.model_source||m.model||"Not stated in the report")}</li></ul><p class="sub">An unusual meter reading can justify checking a schedule. Identifying a faulty device needs additional evidence.</p>`;
 $("#recs").innerHTML=!R?E("Run an analysis first."):!rec?E("This run has no recommendation, so there is nothing to approve."):
  `<div class="rec"><div>${esc(rt)}</div><div class="sub" style="margin:4px 0 0">Run ${esc(R.id)}</div><div class="row">`+(R.choice?`<span class="${R.choice=="approved"?"ok":"no"}">${R.choice=="approved"?"Approved":"Rejected"}${R.recorded_at?" at "+esc(R.recorded_at):""}</span>`:
  `<button class="btn go" ${L.save?"disabled":""} onclick="liveDecide('approved')">Approve</button><button class="btn" ${L.save?"disabled":""} onclick="liveDecide('rejected')">Reject</button>${L.save?"<span class=\"sub\">Saving…</span>":""}`)+`</div></div>`;
 $("#ver").innerHTML=(R?.choice?`<p>Decision saved: <b>${esc(R.choice)}</b>${R.recorded_at?" at "+esc(R.recorded_at):""}. This confirms operator intent only.</p>`:"")+E("Verification against later readings is pending (Member 2). No improvement has been measured.");
 $("#b-alerts").textContent=R&&flag?1:"";$("#b-actions").textContent=R&&rec&&!R.choice?1:"";
 lockInputs(L.busy||L.save);
 $("#foot").textContent="Backend "+(API.base||location.origin)+". Operator key is kept in page memory only."}

run=()=>L.mode==="sample"?_run():liveRun();
render=()=>{
 if(L.mode!=="sample")return liveRender();
 _render();
 for(const id of ["ds","key","con"]) $("#"+id).disabled=S.busy||L.busy;
 $("#foot").textContent="Offline simulation. Decisions stay in this browser.";
};
$("#con").onclick=connect;$("#key").addEventListener("keydown",e=>{if(e.key==="Enter")connect()});
$("#ds").onchange=e=>setMode(e.target.value);
