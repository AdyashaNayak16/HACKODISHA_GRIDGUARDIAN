/* LIVE: FastAPI client, mode switching and saved decisions. The operator key lives in page memory only. */
const L={mode:"sample",user:null,key:"",ds:[],res:null,rows:null,busy:false,save:false,pend:null,msg:""};
API.base=GG_CONFIG.apiBase;
const _run=run,_render=render,esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])),
 norm=t=>String(t).replace("T"," ").slice(0,16),arr=x=>Array.isArray(x)?x:x?.rows||x?.readings||x?.items||x?.datasets||[],
 f1=v=>Number.isFinite(v)?v.toFixed(1):"–",sg=v=>Number.isFinite(v)?(v>=0?"+":"−")+Math.abs(v).toFixed(1):"–",
 uuid=()=>crypto.randomUUID?crypto.randomUUID():Date.now()+"-"+Math.random().toString(16).slice(2),
 LEG0=$(".leg").innerHTML,
 LEG1=`<span><i style="background:var(--cyan)"></i>Actual (solid)</span><span><i style="background:var(--amber)"></i>Forecast (dashed)</span><span><i style="background:var(--red)"></i>Scored interval</span>`;

async function api(m,p,b,h){
 const c=new AbortController(),t=setTimeout(()=>c.abort(),90000);
 try{
  const r=await fetch(API.base+GG_CONFIG.apiPath+p,{method:m,signal:c.signal,body:b?JSON.stringify(b):undefined,
   headers:{...(L.key?{"X-Operator-Key":L.key}:{}),...(b?{"Content-Type":"application/json"}:{}),...h}});
  const j=await r.json().catch(()=>({}));
  if(!r.ok)throw{status:r.status,detail:j.detail};
  return j}
 catch(e){if(e.status)throw e;throw{status:e.name==="AbortError"?"timeout":0}}
 finally{clearTimeout(t)}}

function why(e){
 const d=typeof e.detail==="string"?e.detail:Array.isArray(e.detail)?e.detail.map(x=>x.msg).join("; "):"";
 return e.status===401?(L.user?"Your session expired. Sign in again from My buildings.":"Sign in from My buildings or use a valid demo operator key."):
  e.status===429?"Too many requests. Please wait one minute and try again.":
  e.status===503 && d?d:
  e.status===404?"Dataset or run not found. Check the dataset and run ID."+(d?" "+d:""):
  e.status===422?"The request was not valid"+(d?": "+d:". Check that the interval is inside the allowed range.")+" Your selection is kept, so fix it and press Run again.":
  e.status===409?"Conflict: "+(d||"this decision or request key does not match what was saved."):
  e.status===503?"Backend unavailable. Check that FastAPI is running and ready.":
  e.status==="timeout"?"The request timed out. Press Run again to retry with the same request key.":
  "Cannot reach the backend at "+(API.base||location.origin)+". Is FastAPI running?"}

function lockInputs(locked){
 for(const id of ["ds","iv","key","con","run","inj"]) $("#"+id).disabled=locked;
}

async function connect(){
 if(L.busy||L.save||S.busy)return;
 const oldKey=L.key;
 L.key=L.user?"":$("#key").value.trim();$("#err").textContent="";
 if(!L.key&&!L.user){$("#err").textContent="Open My buildings to sign in, or enter a demo operator key.";return}
 L.busy=true;lockInputs(true);$("#status").textContent="Connecting…";
 try{
  L.ds=arr(await api("GET","/datasets"));
  const nm=x=>x==="mt156-v1"?"MT_156 (real model)":x==="campus-demo-v1"?"Campus (synthetic API demo)":x;
  $("#ds").innerHTML=L.ds.map(x=>`<option value="${esc(x.id)}">${esc(x.source==="building"?x.meter:nm(x.id))}</option>`).join("")+`<option value="sample">Sample week (offline simulation)</option>`;
  setMode($("#ds").value);L.msg="Connected. "+L.ds.length+" datasets available.";liveRender()}
 catch(e){L.key=oldKey;$("#err").textContent=why(e);$("#status").textContent=""}
 finally{L.busy=false;lockInputs(false);if(L.mode==="sample")$("#inj").disabled=S.inj;else liveRender()}}

function setMode(v){
 $("#hint").replaceChildren();
 L.mode=v;L.res=L.rows=L.pend=null;L.msg="";$("#err").textContent="";
 S.inj=false;S.dec={};S.ver=null;S.res=null;
 const sm=v==="sample",d=L.ds.find(x=>x.id===v);
 $("#inj").hidden=$("#vw").hidden=!sm;$("#iv").hidden=sm;$(".leg").innerHTML=sm?LEG0:LEG1;
 if(d){const lo=d.first_analysis_interval,hi=d.last_analysis_interval;
  $("#iv").min=lo??0;if(hi!=null)$("#iv").max=hi;else $("#iv").max=d.interval_count-1;
  $("#iv").value=d.source==="building"?Math.max(0,hi):(v==="campus-demo-v1"?3:(lo??0))}
 $(".leg").hidden=Boolean(d && d.id!=="mt156-v1");
 sm?reset():liveRender()}

async function liveRun(){
 if(L.busy||L.save)return;
 const id=$("#ds").value,iv=Number($("#iv").value);
 if(!L.key&&!L.user){$("#err").textContent="Sign in from My buildings to analyze a meter.";return}
 const site=L.ds.find(s=>s.id===id);
 if(site?.source==="building"&&site.interval_count<=site.first_analysis_interval){$("#err").textContent="Collecting baseline. Upload more readings in My buildings.";return}
 if(!$("#iv").value.trim()||!$("#iv").reportValidity()||!Number.isInteger(iv)){$("#err").textContent="Interval must be a whole number.";return}
 const sig=id+":"+iv;if(!L.pend||L.pend.sig!==sig)L.pend={sig,k:uuid()}; /* same key for retries, new key for a new run */
 L.busy=true;L.res=L.rows=null;$("#err").textContent="";L.msg="Running analysis…";liveRender();
 try{
  const c=await api("POST","/analyses",{dataset_id:id,interval:iv},{"Idempotency-Key":L.pend.k});
  L.msg="Loading report…";liveRender();
  L.res=await api("GET","/analyses/"+c.id);
  if(id==="mt156-v1")L.rows=await api("GET",`/datasets/${id}/readings?offset=${iv}&limit=96`);
  if(L.user) history.replaceState(null,"","/?run="+encodeURIComponent(c.id)+"#overview");
  L.pend=null;L.msg="Run saved."}
 catch(e){$("#err").textContent=why(e);L.msg=""}
 L.busy=false;liveRender()}

function accountUrl(id) {
  return "/account?building="+encodeURIComponent(id);
}

async function updateRun(choice, option) {
  if (L.save || L.busy || !L.res) return;
  const id = L.res.id;
  L.save = true;
  $("#err").textContent = "";
  liveRender();
  try {
    const path = "/analyses/"+id;
    L.res = choice
      ? await api("PUT", path+"/decision", {choice, recommendation_id:option})
      : await api("POST", path+"/verification");
    go("verify");
  } catch (e) {
    $("#err").textContent = why(e);
    if (e.status===409) {
      try { L.res = await api("GET","/analyses/"+id); } catch {}
    }
  } finally {
    L.save = false;
    liveRender();
  }
}

const empty = message => `<div class="empty">${esc(message)}</div>`;
const pretty = text => String(text || "").replaceAll("_"," ");
const when = stamp => stamp ? String(stamp).replace("T"," ").replace("+00:00"," UTC") : "";
const list = items => items?.length ? "<ul>"+items.map(line=>"<li>"+esc(line)+"</li>").join("")+"</ul>" : "";

function investigation(report, workflow) {
  const monitor = workflow.monitoring_result;
  const diagnosis = workflow.diagnosis_result;
  const source = diagnosis?.reasoning_source;
  const method = source === "deterministic_fallback" ? "Rule-based diagnosis" :
    source?.startsWith("featherless") ? "Featherless AI" : source;
  const evidence = (workflow.evidence_refs || []).map(e =>
    pretty(e.metric)+" · "+(Number.isFinite(e.value) ? f1(e.value)+" kW" : String(e.value))+" — "+e.note);
  const summary = diagnosis?.diagnosis_summary || report.diagnosis?.summary || report.diagnosis;
  return `<ul class="tl">
    <li><b>Monitoring</b><p>${esc(monitor?.summary || summary || "See the saved reading in Overview.")}</p>
      <span class="sub">Interval ${esc(L.res.interval)} · ${esc(when(report.model.timestamp))}</span></li>
    <li><b>Forecast source</b><p>${esc(report.provider || "Source unavailable")}</p>${list(evidence)}</li>
    ${diagnosis ? `<li><b>Possible causes</b> ${method ? `<span class="badge sim">${esc(method)}</span>` : ""}
      <p>${esc(summary)}</p>${list(diagnosis.probable_causes)}
      <p class="sub">These are hypotheses. Check site records to confirm the cause.</p></li>` : ""}
    ${report.recommendation ? `<li><b>Recommendations</b><p>${workflow.recommendations?.length || 1} proposed · <a href="#actions">Review actions →</a></p></li>` : ""}
    ${L.res.choice ? `<li><b>Decision</b><p>${esc(L.res.choice)} · <a href="#verify">View verification →</a></p></li>` : ""}
  </ul>`;
}

function renderActions(run, workflow) {
  const box = $("#recs");
  const options = workflow.recommendations?.length ? workflow.recommendations :
    run.report.recommendation ? [{title:run.report.recommendation.action || run.report.recommendation}] : [];
  if (!options.length) {
    box.innerHTML = empty("This run has no recommendation to approve.");
    return;
  }
  const selected = workflow.approval_decision?.approved_recommendation_id;
  box.innerHTML = run.choice
    ? `<p>Decision saved · <strong>${esc(run.choice)}</strong> · <a href="#verify">View verification →</a></p>`
    : '<p>Choose one option or reject all. Your choice is final for this analysis. Equipment settings stay unchanged.</p>';
  for (const item of options) {
    const chosen = run.choice === "approved" && (!selected || item.recommendation_id === selected);
    const card = document.createElement("article");
    card.className = "rec"+(chosen ? " selected" : "");
    card.innerHTML = `<h3>${esc(item.title)}</h3>
      ${item.rationale ? `<p>${esc(item.rationale)}</p>` : ""}
      <div class="actions">
        ${item.risk_level ? `<span class="badge sim">${esc(item.risk_level)} risk</span>` : ""}
        ${item.target_reduction_kw > 0 ? `<span>Target reduction · ${f1(item.target_reduction_kw)} kW</span>` : ""}
        ${chosen ? '<b class="ok">✓ Approved</b>' : ""}
      </div>
      ${item.estimated_cost_impact ? `<p class="sub">${esc(item.estimated_cost_impact)}</p>` : ""}`;
    if (!run.choice) {
      const approve = document.createElement("button");
      approve.className = "btn go";
      approve.textContent = "Approve this option";
      approve.disabled = L.save;
      approve.onclick = () => updateRun("approved",item.recommendation_id);
      const row = document.createElement("div");
      row.className = "row";
      row.append(approve);
      card.append(row);
    }
    box.append(card);
  }
  if (!run.choice) {
    const reject = document.createElement("button");
    reject.className = "btn";
    reject.textContent = "Reject all";
    reject.disabled = L.save;
    reject.onclick = () => updateRun("rejected");
    box.append(reject);
  }
}

function renderVerification(run, workflow) {
  const box = $("#ver");
  const result = workflow.verification_result;
  const at = run.recorded_at ? " · "+new Date(run.recorded_at).toLocaleString() : "";
  if (run.choice === "rejected" || result?.verdict === "SKIPPED") {
    box.innerHTML = `<h3>Verification skipped</h3><p>Recommendations rejected${esc(at)}.</p>`;
  } else if (workflow.status === "AWAITING_READINGS") {
    box.innerHTML = `<h3>Waiting for more readings</h3><p>Approved${esc(at)}</p>
      <p>Verification needs 16 consecutive readings after interval ${run.interval}. Add data through interval ${run.interval+16}, then check again.</p>
      <div class="actions"><a class="btn" href="${accountUrl(run.dataset_id)}">Add readings</a>
      <button id="refresh-verification" class="btn go" ${L.save?"disabled":""}>${L.save?"Checking…":"Check again"}</button></div>
      <p role="status" id="verification-feedback"></p>`;
    $("#refresh-verification").onclick = async () => {
      await updateRun();
      if ($("#verification-feedback") && !$("#err").textContent) {
        $("#verification-feedback").textContent = "Still waiting for the full four hours of readings.";
      }
    };
  } else if (result && run.choice === "approved") {
    const readings = workflow.later_readings || [];
    const simulated = result.contains_simulated_readings;
    box.innerHTML = `<div class="bar"><h3>Approved${esc(at)}</h3>
      <span class="badge ${simulated?"sim":"low"}">${simulated?"Simulated readings":"Recorded readings"}</span></div>
      <div class="verdict ${result.verdict==="RESOLVED"?"":"review"}"><b>${esc(result.verdict)}</b><p>${esc(result.summary)}</p></div>
      <p>Expected baseline · ${f1(result.baseline_expected_kw)} kW<br>Observed mean · ${f1(result.observed_avg_kw)} kW</p>
      <p class="sub">${esc(result.comparison_rule)}</p>
      <p>This comparison cannot establish that an action caused a change in consumption.</p>
      ${readings.length ? `<details><summary>View ${readings.length} follow-up readings</summary><table><thead><tr><th>Interval start</th><th>Power</th></tr></thead><tbody>
        ${readings.map(p=>`<tr><td>${esc(when(p.timestamp))}</td><td>${f1(p.consumption_kw)} kW</td></tr>`).join("")}</tbody></table></details>` : ""}`;
  } else if (run.choice) {
    box.innerHTML = empty("This saved decision has no verification report.");
  } else if (run.report.recommendation) {
    box.innerHTML = '<p>Verification starts after approval. <a href="#actions">Review options →</a></p>';
  } else {
    box.innerHTML = empty("There is no approved recommendation to verify.");
  }
}

function runStatus(run, workflow, site) {
  if (L.busy) return L.msg;
  if (!run && site?.readings_needed_for_analysis) return "Add "+site.readings_needed_for_analysis+" more readings before analysis.";
  if (!run) return "Select an interval and run an analysis.";
  if (workflow.status==="AWAITING_READINGS") return "Approved. Waiting for four hours of follow-up readings.";
  if (run.choice) return "Decision saved · "+run.choice+(workflow.verification_result ? " · "+workflow.verification_result.verdict : "");
  if (run.report.recommendation) return "Unusual usage detected. Review the recommended actions.";
  if (run.report.model.calibration_status==="needs_review") return "Accuracy check failed. Anomaly alerts withheld.";
  return "Analysis complete. No action needed.";
}

function liveRender() {
  const run = L.res, report = run?.report || {}, m = report.model || {}, workflow = report.workflow || {};
  const site = L.ds.find(s => s.id===L.mode), personal = site?.source==="building", mt = L.mode==="mt156-v1";
  const power = mt || personal, unit = power ? "kW" : "kWh";
  const observed = power ? m.actual_kw : m.actual_kwh, expected = power ? m.expected_kw : m.expected_kwh;
  const delta = observed-expected, flag = power ? m.is_anomaly : m.flagged;
  const threshold = personal ? "above "+f1(m.threshold_kw)+" kW" : mt ? "above 44 kW" : "at least 25 kWh";
  const waiting = workflow.status === "AWAITING_READINGS", pending = report.recommendation && !run.choice;
  const stage = !run ? 0 : pending ? 1 : waiting ? 2 : 3;
  const steps = run && !report.recommendation ? ["Analysis"] : ["Analysis","Decision","Verification"];
  $("#steps").innerHTML = steps.map((name,i) => {
    const done = i<stage;
    return `<span class="chip ${done?"done":i===stage?(L.busy?"act":"wait"):""}">${done?"✓ ":""}${name}</span>`;
  }).join("");
  $("#status").textContent = runStatus(run,workflow,site);
  $("#hint").innerHTML = pending ? '<a href="#actions">Review options →</a>' :
    run?.choice ? '<a href="#verify">View verification →</a>' :
    personal ? `<a href="${accountUrl(site.id)}">Meter history and forecast →</a>` : "";
  $("#meta").textContent = [personal ? site.meter : mt ? "MT_156 · Historical meter" : "Campus · Synthetic demo",
    run ? "Interval "+run.interval+" · "+when(m.timestamp) : "Available intervals "+$("#iv").min+"–"+$("#iv").max,
    mt ? "Portugal local time" : personal ? "Analysis timestamps in UTC" : "Hourly energy"].join(" · ");
  if (!run && site?.readings_needed_for_analysis) $("#meta").textContent = site.meter+" · "+site.interval_count+" readings";
  $("#kpi").innerHTML = [
    ["Observed",f1(observed)+" "+unit,"cyan"],["Expected",f1(expected)+" "+unit,"amber"],
    ["Difference",sg(delta)+" "+unit,flag?"red":""],
    ["Result",flag==null?"Withheld":flag?"Anomaly":"Normal",flag==null?"amber":flag?"red":"green"]
  ].map(([title,value,color])=>`<div class="kpi ${color}"><span>${title}</span><b>${run?value:"–"}</b></div>`).join("");

  const main = $("#main");
  $(".leg").hidden = !mt || !run;
  if (!run) {
    main.innerHTML = empty(L.busy ? L.msg : site?.readings_needed_for_analysis ?
      "Upload 14 days of history and one more reading to begin." :
      mt ? "Try interval 105782 for a historical spike or 672 for a normal reading." :
      personal ? "Run analysis to compare a reading with your building’s baseline." :
      "Run interval 3 to investigate a simulated campus spike.");
  } else if (mt) {
    const values = new Map(arr(L.rows).map(r=>[norm(r.timestamp),r.kw]));
    const points = (m.forecast||[]).map((p,i)=>({i,ts:norm(p.timestamp),forecast:p.expected_kw,actual:values.get(norm(p.timestamp))}));
    if (!points.length || points.some(p=>!Number.isFinite(p.actual))) {
      main.innerHTML = empty("Actual readings do not match the forecast window. Reopen the report to retry.");
    } else {
      main.innerHTML = '<p class="sub">24-hour replay. The marker identifies the one scored interval.</p><div id="chart"></div>';
      chart($("#chart"),points,[{k:"forecast",c:"var(--amber)",d:1},{k:"actual",c:"var(--cyan)"}],
        {dots:new Set([0]),label:"Forecast and recorded power in kW",step:12,lab:i=>esc(points[i].ts.slice(11))});
    }
  } else {
    const max = Math.max(observed,expected,1);
    main.innerHTML = [["Observed",observed],["Expected",expected]].map(([title,v]) =>
      `<div class="compare-row">${title} · ${f1(v)} ${unit}<div style="width:${100*v/max}%"></div></div>`).join("");
    if (personal) main.insertAdjacentHTML("beforeend",`<p class="sub">Expected power uses your building’s historical median for this quarter hour. Validation error · ${m.validation_wape==null?"unavailable":f1(m.validation_wape*100)+"%"}</p>`);
  }
  if (run) {
    const severity = workflow.monitoring_result?.severity;
    $("#alerts").innerHTML = flag == null ? empty("Baseline under review. No anomaly verdict for this reading.") :
      flag ? `<div class="alert high"><span class="badge high">${esc(severity || "Anomaly")}</span>
        <div class="big">${sg(delta)} ${unit}</div><p>${esc(when(m.timestamp))} · Interval ${run.interval}</p>
        <p>Flagged when the absolute difference is ${threshold}.</p><a href="#investigation">View evidence →</a></div>` :
      empty("No alert. The absolute difference of "+f1(Math.abs(delta))+" "+unit+" is within range.");
    $("#report").innerHTML = investigation(report,workflow);
    renderActions(run,workflow);
    renderVerification(run,workflow);
  } else {
    for (const id of ["alerts","report","recs","ver"]) $("#"+id).innerHTML = empty("Run an analysis to see results here.");
  }
  $("#b-alerts").textContent = flag ? "1" : "";
  $("#b-actions").textContent = pending ? "1" : "";
  lockInputs(L.busy||L.save);
  if (site?.readings_needed_for_analysis) $("#run").disabled = true;
  $("#foot").textContent = L.user ? "Signed in as "+L.user+" · Analyses are saved to your account." : "Shared demo workspace · Your operator key stays in page memory.";
}

run=()=>L.mode==="sample"?_run():liveRun();
render=()=>{
 if(L.mode!=="sample")return liveRender();
 _render();
 for(const id of ["ds","key","con"]) $("#"+id).disabled=S.busy||L.busy;
 $("#foot").textContent="Offline simulation. Decisions stay in this browser.";
};
$("#con").onclick=connect;$("#key").addEventListener("keydown",e=>{if(e.key==="Enter")connect()});
$("#access-demo").onclick=()=>{
  $("#demo-auth").hidden=!$("#demo-auth").hidden;
  $("#access-demo").setAttribute("aria-expanded",String(!$("#demo-auth").hidden));
  if(!$("#demo-auth").hidden) $("#key").focus();
};
$("#ds").onchange=e=>{
  setMode(e.target.value);
  if(L.user) history.replaceState(null,"","/?building="+encodeURIComponent(L.mode)+"#overview");
  go("overview");route();
};
$("#iv").oninput=()=>{
  if(L.res && Number($("#iv").value)!==L.res.interval){
    L.res=L.rows=null;
    if(L.user) history.replaceState(null,"","/?building="+encodeURIComponent(L.mode)+"#overview");
    go("overview");route();liveRender();
  }
};
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});

async function restoreAccount(){
 if(location.port==="5500"||location.protocol==="file:"){
  const link=GG_CONFIG.apiBase+"/account";
  document.querySelectorAll('a[href="/account"]').forEach(a=>a.href=link);
  return;
 }
 const params=new URLSearchParams(location.search);
 const response=await fetch("/api/v1/auth/me");
 if(response.status===401){
   if(params.has("run") || params.has("building")) {
     $("#err").textContent="Sign in from My buildings to open this saved data. The sample below is offline.";
   }
   return;
 }
 if(!response.ok)throw Error("Could not load account");
 L.user=(await response.json()).username;
 $("#access-demo").hidden=$("#demo-auth").hidden=true;
 $("#account-link").textContent="My buildings";
 await connect();
 if(!L.ds.length)return;
 let selection=params.get("building");
 if(params.has("run")){
   L.busy=true;lockInputs(true);
   try{
     const result=await api("GET","/analyses/"+encodeURIComponent(params.get("run")));
     selection=result.dataset_id;
     if(!L.ds.some(d=>d.id===selection))throw {status:404};
     $("#ds").value=selection;
     setMode(selection);
     $("#iv").value=result.interval;
     L.res=result;
     if(selection==="mt156-v1") L.rows=await api("GET","/datasets/mt156-v1/readings?offset="+result.interval+"&limit=96");
   } finally { L.busy=false;liveRender(); }
 } else if(selection && (selection==="sample" || L.ds.some(d=>d.id===selection))){
   $("#ds").value=selection;
   setMode(selection);
 } else if(selection){
   $("#err").textContent="Building unavailable for this account.";
 }
}
restoreAccount().catch(e=>{$("#err").textContent=e.status?why(e):"Could not open the account or saved run. Open My buildings to retry.";});
