/* APP: charts, analysis, agent run, pages and hero swipe */
const $=s=>document.querySelector(s),sleep=ms=>new Promise(r=>setTimeout(r,ms));
/* Backend adapter: set API.base (e.g. "http://localhost:8000") and swap the sample logic in run() and decide() for fetch calls */
const API={base:null};

const TH=44,START=Date.UTC(2013,2,4),DN=["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];
const STEPS=["Monitor","Forecast","Diagnose","Optimize","Verify"];
const S={inj:false,view:-1,series:[],stage:-1,paused:false,busy:false,res:null,dec:{},ver:null};
const pad=n=>String(n).padStart(2,"0"),dt=i=>new Date(START+i*9e5),avg=a=>a.reduce((t,x)=>t+x,0)/a.length;
const stamp=i=>{const d=dt(i);return`${d.getUTCFullYear()}-${pad(d.getUTCMonth()+1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`};
const hm=i=>stamp(i).slice(11),dlab=i=>DN[dt(i).getUTCDay()]+" "+dt(i).getUTCDate()+" Mar";
/* Placeholder forecast: average of the same time slot on weekdays or weekend days, smoothed. Replace with the model output. */
const EXP=(()=>{const k=i=>(i>=480?96:0)+i%96,m={};KW.forEach((v,i)=>(m[k(i)]=m[k(i)]||[]).push(v));
 const raw=KW.map((_,i)=>avg(m[k(i)]));return raw.map((_,i)=>avg(raw.slice(Math.max(0,i-4),i+5)))})();
function build(){S.series=KW.map((v,i)=>{let a=v;if(S.inj&&i>=244&&i<=255)a=EXP[i]+80+(i%4)*6;
 return{i,ts:stamp(i),actual:+a.toFixed(1),forecast:+EXP[i].toFixed(1),lower:EXP[i]-TH,upper:EXP[i]+TH}})}
function chart(el,data,ser,o){
 const W=Math.max(280, Math.min(680, el.clientWidth || 680)),H=250,L=44,R=10,T=10,B=24,all=[];
 data.forEach(d=>{ser.forEach(s=>all.push(d[s.k]));if(o.band)all.push(d.lower,d.upper)});
 const lo=Math.max(0,Math.floor(Math.min(...all)*.92)),hi=Math.ceil(Math.max(...all)*1.05),n=data.length;
 const x=i=>L+i*(W-L-R)/(n-1),y=v=>T+(1-(Math.max(lo,v)-lo)/(hi-lo))*(H-T-B);let g="";
 for(let t=0;t<=4;t++){const v=lo+(hi-lo)*t/4;g+=`<line class="gl" x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${L-6}" y="${y(v)+4}" text-anchor="end">${Math.round(v)}</text>`}
 g+=`<text class="ax" x="${L}" y="9">kW</text>`;
 for(let i=0;i<n;i+=W<440 ? o.step*2 : o.step)g+=`<text class="ax" x="${x(i)}" y="${H-6}" text-anchor="${i?"middle":"start"}">${o.lab(data[i].i)}</text>`;
 if(o.band){const u=data.map((d,i)=>x(i)+","+y(d.upper)).join(" "),l=data.map((d,i)=>x(i)+","+y(d.lower)).reverse().join(" ");g+=`<polygon class="band" points="${u} ${l}"/>`}
 ser.forEach(s=>{g+=`<polyline class="ln ${s.d?"dash":""}" fill="none" style="stroke:${s.c}" points="${data.map((d,i)=>x(i)+","+y(d[s.k])).join(" ")}"/>`});
 if(o.dots)data.forEach((d,i)=>{if(o.dots.has(d.i))g+=`<circle class="dot" r="3.5" cx="${x(i)}" cy="${y(d.actual)}"/>`});
 el.innerHTML=`<svg class="ch" viewBox="0 0 ${W} ${H}" role="img" aria-label="${o.label}">${g}</svg>`}
function analyze(){
 const s=S.series,sc=i=>Math.abs(s[i].actual-s[i].forecast),runs=[];let st=null;
 for(let i=0;i<=s.length;i++){const h=i<s.length&&sc(i)>TH;if(h&&st==null)st=i;if(!h&&st!=null){if(i-st>=2)runs.push([st,i-1]);st=null}}
 if(!runs.length)return{anoms:[]};
 const anoms=runs.map(([a,b],k)=>{let pk=a;for(let i=a;i<=b;i++)if(sc(i)>sc(pk))pk=i;
  const score=sc(pk),dev=s[pk].actual-s[pk].forecast,extra=s.slice(a,b+1).reduce((t,x)=>t+x.actual-x.forecast,0)/4;
  return{id:"a"+(k+1),a,b,from:hm(a),to:hm(b+1),day:dlab(a),peak:s[pk].actual,exp:s[pk].forecast,dev,score,extra,n:b-a+1,sev:score>=88?"high":score>=66?"medium":"low",idx:Array.from({length:b-a+1},(_,j)=>a+j)}});
 const m=anoms.reduce((x,y)=>y.score>x.score?y:x),sur=m.dev>0,sc0=m.score.toFixed(0);
 return{anoms,m,sur,flag:new Set(anoms.flatMap(x=>x.idx)),
  diag:{summary:`Load ran up to ${sc0} kW ${sur?"above":"below"} forecast on ${m.day} from ${m.from} to ${m.to}. It matched the forecast outside that window, which points to ${sur?"equipment running outside its schedule.":"equipment tripping off or a metering fault."}`,
   evidence:[`${m.n} readings in a row (${m.n*15} minutes) were more than ${TH} kW from the forecast`,`Peak anomaly score ${sc0} kW against the ${TH} kW threshold`,"The rest of the week stayed inside the expected range"]},
  recs:sur?[{id:"r1",action:"Shift flexible loads, such as pre-cooling, out of the affected window",save:Math.round(m.extra*.55)},{id:"r2",action:"Stagger start-up of large equipment",save:Math.round(m.extra*.3)}]:[{id:"r1",action:"Inspect the feeder and meter for the affected period",save:0}]}}
async function run(){
 if(S.busy)return;S.busy=true;S.res=null;S.dec={};S.ver=null;S.paused=false;
 for(let i=0;i<4;i++){S.stage=i;if(i==2){S.res=analyze();if(S.res.m){S.view=Math.floor(S.res.m.a/96);$("#vw").value=S.view}}render();await sleep(900)}
 if(!S.res.anoms.length){S.stage=5;S.busy=false;render();return}
 S.stage=4;S.paused=true;S.busy=false;render();go("actions")}
async function decide(id,d){
 S.dec[id]=d;render();
 if(Object.keys(S.dec).length<S.res.recs.length)return;
 if(!Object.values(S.dec).includes("approve")){S.stage=5;S.paused=false;render();return}
 S.paused=false;S.busy=true;render();await sleep(1400);
 const m=S.res.m,sur=S.res.sur,rows=[];
 for(let i=Math.max(0,m.a-4);i<=Math.min(671,m.b+16);i++)rows.push({i,ts:stamp(i),expected:+EXP[i].toFixed(1),observed:+(i<=m.b?S.series[i].actual:EXP[i]*(sur?.9:1)+((i*7)%5-2)*1.5).toFixed(1)});
 const w=rows.filter(r=>r.i>m.b),me=avg(w.map(r=>r.expected)),gap=(avg(w.map(r=>r.observed))-me)/me*100;
 S.ver={rows,gap,ok:sur?gap<=-5:Math.abs(gap)<5};S.stage=5;S.busy=false;render();go("verify")}
function render(){
 const R=S.res,st=S.stage,hasA=R&&R.anoms.length,V=S.view<0?S.series:S.series.slice(S.view*96,S.view*96+96);
 $("#steps").innerHTML=STEPS.map((n,i)=>{let c=i<S.stage?"done":i==S.stage?(S.paused?"wait":"act"):"";return`<span class="chip ${c}">${i<S.stage?"✓ ":""}${n}</span>`}).join("");
 $("#status").textContent=st<0?"Ready. Press Run analysis to start the agents.":st==5?(hasA?"Run complete.":"Run complete. Load stayed inside the expected range, so there is nothing to act on."):S.paused?"Paused. Waiting for your decision on the recommendations.":"Agents are working…";
 $("#meta").textContent=`Meter MT_156, UCI Electricity Load Diagrams. Average power in kW every 15 minutes, Portugal local time. This offline forecast uses the sample week.${S.inj?" An anomaly was injected for this demo.":""}`;
 $("#vw").value=S.view;$("#run").disabled=S.busy;$("#inj").disabled=S.busy||S.inj;
 chart($("#main"),V,[{k:"forecast",c:"var(--amber)",d:1},{k:"actual",c:"var(--cyan)"}],{band:1,dots:hasA?R.flag:null,label:"Actual and forecast power in kW",step:S.view<0?96:12,lab:S.view<0?dlab:hm});
 const sv=hasA&&R.sur?R.recs.reduce((t,r)=>t+r.save,0):0;
 $("#kpi").innerHTML=[["Peak load",Math.max(...V.map(x=>x.actual)).toFixed(0)+" kW","cyan"],["Average load",avg(V.map(x=>x.actual)).toFixed(0)+" kW","amber"],["Anomaly windows",R?R.anoms.length:"–",hasA?"red":""],["Simulated saving",sv?sv+" kWh":"–","green"]].map(k=>`<div class="kpi ${k[2]}"><span>${k[0]}</span><b>${k[1]}</b></div>`).join("");
 $("#b-alerts").textContent=hasA?R.anoms.length:"";
 $("#b-actions").textContent=hasA&&st>=4&&st<5?R.recs.length-Object.keys(S.dec).length||"":"";
 $("#alerts").innerHTML=!R?`<div class="empty">No analysis yet.</div>`:!hasA?`<div class="empty">No anomalies found.</div>`:R.anoms.map(a=>`<div class="alert ${a.sev}"><span class="badge ${a.sev}">${a.sev} severity</span><div class="big">${a.dev>0?"+":"−"}${a.score.toFixed(0)} kW</div><div>${a.day}, ${a.from} to ${a.to}, ${a.n} readings outside the range</div><div class="sub" style="margin:6px 0 0">Anomaly score ${a.score.toFixed(1)} kW (threshold ${TH} kW). Peak ${a.peak} kW against ${a.exp} kW expected.</div></div>`).join("");
 let tl="";
 if(st>=1)tl+=`<li><b>Monitoring agent</b><br>${hasA?`Flagged ${R.flag.size} readings more than ${TH} kW from the forecast.`:"Checked every reading against the forecast."}</li>`;
 if(st>=2)tl+=`<li><b>Forecasting agent</b><br>${hasA?`Expected ${R.m.exp} kW at the peak of the anomaly.`:"Forecast ready."} The normal range is the forecast plus or minus ${TH} kW.</li>`;
 if(st>=3&&hasA)tl+=`<li><b>Diagnosis agent</b><br>${R.diag.summary}<ul>${R.diag.evidence.map(e=>`<li>${e}</li>`).join("")}</ul></li>`;
 if(st>=4&&hasA)tl+=`<li><b>Optimization agent</b><br>Proposed ${R.recs.length} action${R.recs.length>1?"s":""}.${sv?` Estimated saving ${sv} kWh.`:""}</li>`;
 if(st>=5&&S.ver)tl+=`<li><b>Verification agent</b><br>Compared the 4 hours after the approved actions with the forecast. Mean load was ${Math.abs(S.ver.gap).toFixed(1)}% ${S.ver.gap<0?"below":"above"} expected.</li>`;
 $("#report").innerHTML=tl?`<ul class="tl">${tl}</ul>`:`<div class="empty">The agents’ findings appear here as they work.</div>`;
 $("#recs").innerHTML=hasA&&st>=4?R.recs.map(r=>{const x=S.dec[r.id];return`<div class="rec"><div>${r.action}</div><div class="sub" style="margin:4px 0 0">${r.save?`Estimated saving ${r.save} kWh. `:""}Simulated. No real equipment is controlled.</div><div class="row">${x?`<span class="${x=="approve"?"ok":"no"}">${x=="approve"?"Approved":"Rejected"}</span>`:`<button class="btn go" onclick="decide('${r.id}','approve')">Approve</button><button class="btn" onclick="decide('${r.id}','reject')">Reject</button>`}</div></div>`}).join(""):`<div class="empty">${R&&!hasA?"Nothing to recommend.":"Recommendations appear after the diagnosis."}</div>`;
 if(S.ver){const v=S.ver;chart($("#ver"),v.rows,[{k:"expected",c:"var(--amber)"},{k:"observed",c:"var(--green)",d:1}],{label:"Expected and observed power in kW after approval",step:4,lab:hm});
  $("#ver").insertAdjacentHTML("afterbegin",`<div class="leg"><span><i style="background:var(--amber)"></i>Expected</span><span><i style="background:var(--green)"></i>Observed</span><span class="badge sim">Simulated later readings</span></div>`);
  $("#ver").insertAdjacentHTML("beforeend",`<div class="verdict" ${v.ok?"":'style="border-color:var(--amber);background:rgba(255,182,39,.1)"'}><b class="${v.ok?"ok":""}">${v.ok?(R.sur?"Improved.":"Back in range."):"Not improved yet."}</b> Over the 4-hour window, mean load is ${Math.abs(v.gap).toFixed(1)}% ${v.gap<0?"below":"above"} expected. The rule is ${R.sur?"5% or more below":"within 5% of"} expected. These later readings are simulated, not measured.</div>`)}
 else $("#ver").innerHTML=`<div class="empty">${st==5?"No actions were approved, so there is nothing to verify.":"After you approve an action, the agents compare later readings with the forecast here."}</div>`;
 $("#foot").textContent=API.base?"Connected to "+API.base:"Showing the sample week from sample_MT_156_week.csv. Enter the operator key and press Connect to use the backend."}
const PAGES=["overview","alerts","investigation","actions","verify"],go=p=>{location.hash=p};
function route(){const h=location.hash.slice(1),p=PAGES.includes(h)?h:"overview";
 document.querySelectorAll(".page").forEach(e=>e.classList.toggle("on",e.id==="p-"+p));
 document.querySelectorAll("nav a").forEach(a=>a.classList.toggle("cur",a.getAttribute("href")==="#"+p));$("#dash").scrollTop=0}
addEventListener("hashchange",route);
function reset(){S.stage=-1;S.paused=false;S.res=null;S.dec={};S.ver=null;S.busy=false;S.view=-1;build();render()}
$("#vw").innerHTML=`<option value="-1">Whole week</option>`+[0,1,2,3,4,5,6].map(d=>`<option value="${d}">${dlab(d*96)}</option>`).join("");
$("#vw").onchange=e=>{S.view=+e.target.value;render()};
$("#inj").onclick=()=>{S.inj=true;reset()};
$("#run").onclick=()=>{go("overview");run()};
/* hero swipe */
const hero=$("#hero");let y0=null;
const open=()=>{hero.classList.add("up");hero.inert=true;$("#dash").inert=false},
 close=()=>{hero.classList.remove("up");hero.inert=false;$("#dash").inert=true};
if(location.hash || location.search) open(); else close();
hero.addEventListener("pointerdown",e=>y0=e.clientY);
hero.addEventListener("pointerup",e=>{if(y0!==null&&y0-e.clientY>40)open();y0=null});
hero.addEventListener("wheel",e=>{if(e.deltaY>10)open()},{passive:true});
$("#cue").onclick=open;$("#back").onclick=close;
addEventListener("keydown",e=>{
 if(!hero.inert && !e.target.closest("a,button,input") && ["ArrowDown","Enter"," "].includes(e.key)){
  e.preventDefault();open();$("#back").focus();
 }
});
