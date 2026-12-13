const $ = s => document.querySelector(s);
let datasets = [], site, preview, historyOffset = 0;
const pageSize = 8;
const number = v => v.toLocaleString(undefined, {maximumFractionDigits: 2});
const label = id => datasets.find(d => d.id === id)?.meter || id;
const base = () => "buildings/" + encodeURIComponent(site.id);

function notice(message, error = false) {
  $("#notice").textContent = message;
  $("#notice").classList.toggle("problem", error);
}

async function api(path, method = "GET", body, csv = false) {
  const response = await fetch("/api/v1/" + path, {
    method, headers: body === undefined ? {} : {"Content-Type": csv ? "text/csv" : "application/json"},
    body: csv ? body : JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && !$("#workspace").hidden && path !== "auth/change-password") {
      location.replace("/account");
    }
    const detail = Array.isArray(data.detail) ? data.detail.map(e => e.msg).join(". ") : data.detail;
    throw Error(detail || "Request failed. Try again.");
  }
  return data;
}

// Serialize form actions so a slow response cannot be shown for a different building.
async function task(fn) {
  if (document.body.inert) return;
  document.body.inert = true;
  document.body.classList.add("working");
  notice("Working…");
  try {
    await fn();
    if ($("#notice").textContent === "Working…") notice("");
  } catch (e) {
    notice(e.message, true);
  } finally {
    document.body.inert = false;
    document.body.classList.remove("working");
  }
}
const on = (selector, event, fn) => $(selector).addEventListener(event, e => {
  e.preventDefault();
  task(() => fn(e));
});
const form = (selector, fn) => on(selector, "submit", e => fn(e.target.elements, e.submitter));
function choose(first, second, active) {
  $(first).setAttribute("aria-pressed", String(!active));
  $(second).setAttribute("aria-pressed", String(active));
}

function localTime(timestamp) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone:site.timezone, year:"numeric",month:"2-digit",day:"2-digit",
    hour:"2-digit",minute:"2-digit",hourCycle:"h23"
  }).formatToParts(new Date(timestamp));
  const t = Object.fromEntries(parts.map(p => [p.type,p.value]));
  return t.year+"-"+t.month+"-"+t.day+"T"+t.hour+":"+t.minute;
}

function drawSeries(rows, future) {
  const box = $("#power-chart");
  if (!rows.length) {
    box.textContent = "Add your first reading to see power demand here.";
    return;
  }
  const values = rows.map(row => future ? row.expected_kw : row.kw);
  const max = Math.max(...values), min = Math.min(...values);
  const top = Math.max(1, max * 1.08), floor = Math.max(0, min - (top - min) * 0.2);
  const color = future ? "var(--amber)" : "var(--cyan)";
  const start = localTime(rows[0].timestamp), end = localTime(rows.at(-1).timestamp);
  const x = i => 12 + 476 * i / Math.max(values.length - 1, 1);
  const y = v => 10 + 126 * (top - v) / (top - floor);
  const line = values.map((v,i) => x(i) + "," + y(v)).join(" ");
  const ticks = [0,1,2,3].map(i => '<line class="gl" x1="12" x2="488" y1="'+(10+i*42)+'" y2="'+(10+i*42)+'"/>').join("");
  box.innerHTML = `<div class="meter-stats"><div>${future ? "Predicted peak" : "Peak"}<strong>${number(max)} kW</strong></div>
    <div>Average<strong>${number(values.reduce((s,n) => s+n,0)/values.length)} kW</strong></div>
    <div>Energy<strong>${number(values.reduce((s,n) => s+n,0)/4)} kWh</strong></div></div>
    <svg viewBox="0 0 500 150" role="img" aria-label="${future?"Forecast":"Recorded"} quarter-hour power between ${number(min)} and ${number(max)} kW">
      <defs><linearGradient id="tint" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".24"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
      ${ticks}<polygon points="12,140 ${line} ${x(values.length-1)},140" fill="url(#tint)"/>
      <polyline points="${line}" stroke="${color}" fill="none" stroke-width="2.5" stroke-linejoin="round"/>
      ${values.map((v,i) => `<circle cx="${x(i)}" cy="${y(v)}" r="4" fill="${color}" class="meter-dot"><title>${localTime(rows[i].timestamp).replace("T"," ")} · ${number(v)} kW</title></circle>`).join("")}
    </svg><div class="bar sub"><span>${start.replace("T"," ")}</span><span>${end.replace("T"," ")}</span></div>`;
}

async function series(future) {
  choose("#recent", "#future", future);
  const box = $("#power-chart"), quality = $("#quality");
  box.textContent = "";
  quality.textContent = "";
  if (!future) {
    const rows = site.interval_count ? await api("datasets/"+site.id+"/readings?offset="+Math.max(0,site.interval_count-96)+"&limit=96") : [];
    drawSeries(rows, false);
    if (rows.length) quality.textContent = "Latest " + rows.length + " readings · 15-minute averages";
    return;
  }
  if (site.readings_needed_for_forecast) {
    box.textContent = "Forecasts need 14 complete days. Add " + number(site.readings_needed_for_forecast) + " more readings.";
    return;
  }
  const result = await api(base()+"/forecast");
  if (result.calibration_status !== "ready") {
    box.textContent = "Forecast withheld. Recent readings did not pass the accuracy check. Review your meter data before relying on predictions.";
  } else {
    drawSeries(result.forecast, true);
  }
  quality.textContent = "Next 24 hours · Building baseline · Validation error " +
    (result.validation_wape == null ? "unavailable" : number(result.validation_wape*100)+"%");
}

function invalidatePreview() {
  preview = null;
  $("#save").disabled = true;
  $("#sample").textContent = "";
}

function updateDownload() {
  $("#download").href = "/api/v1/"+base()+"/export?limit=10000&offset="+$("#range").value;
}

async function selectBuilding() {
  invalidatePreview();
  $("#upload").reset();
  $("#manual").reset();
  $("#rename").hidden = $("#meter-panel").hidden = true;
  const id = $("#my-building").value;
  if (!id) return;
  site = await api("buildings/"+encodeURIComponent(id));
  const count = site.interval_count;
  const needed = site.readings_needed_for_analysis;
  $("#details").textContent = site.timezone+" · "+number(count)+" readings · "+
    (needed ? number(needed)+" more needed for analysis" : "Ready for analysis");
  $("#analyze").hidden = !!needed;
  $("#analyze").href = "/?building="+encodeURIComponent(site.id)+"#overview";
  $("#exports").hidden = !count;
  $("#range").replaceChildren();
  for (let i=0; i<count; i+=10000) {
    $("#range").add(new Option(number(i+1)+" – "+number(Math.min(count,i+10000)),i));
  }
  updateDownload();
  const next = site.last_reading && localTime(Date.parse(site.last_reading.timestamp)+900000);
  $("#manual").elements.time.value = next || "";
  $("#next-time").textContent = next ? "Next interval starts "+next.replace("T"," ")+" · "+site.timezone : "Use your building’s local time.";
  $("#meter-panel").hidden = false;
  await series(false);
}

async function historyPage(offset) {
  const filter = $("#filter").value;
  const rows = await api("analyses?offset="+offset+"&limit="+(pageSize+1)+(filter?"&dataset_id="+encodeURIComponent(filter):""));
  historyOffset = offset;
  const list = $("#history");
  list.replaceChildren();
  if (!rows.length) list.textContent = "No saved analyses for this selection.";
  for (const run of rows.slice(0,pageSize)) {
    const item = document.createElement("li"), link = document.createElement("a");
    link.href = "/?run="+encodeURIComponent(run.id)+"#overview";
    for (const value of [label(run.dataset_id), "Interval "+run.interval, new Date(run.created*1000).toLocaleString(), run.choice || "View report →"]) {
      const part = document.createElement("span");
      part.textContent = value;
      link.append(part);
    }
    item.append(link);
    list.append(item);
  }
  $("#prev").disabled = !offset;
  $("#next").disabled = rows.length <= pageSize;
  $("#page").textContent = "Page "+(1+offset/pageSize);
  $("#paging").hidden = !offset && rows.length <= pageSize;
}

async function loadWorkspace(selected) {
  const filter = $("#filter").value;
  const [sites, all] = await Promise.all([api("buildings"), api("datasets")]);
  datasets = all;
  $("#my-building").replaceChildren(...sites.map(s => new Option(s.meter,s.id)));
  if (sites.some(s => s.id === selected)) $("#my-building").value = selected;
  $("#new-site").hidden = !!sites.length;
  $("#add").hidden = !sites.length;
  $("#filter").replaceChildren(new Option("All datasets",""), ...all.map(s => new Option(s.meter,s.id)));
  $("#filter").value = filter;
  await selectBuilding();
  await historyPage(0);
}

function showRecovery(data) {
  if (!data.recovery_code) return;
  $("#recovery-value").textContent = data.recovery_code;
  $("#recovery-card").hidden = false;
  $("#recovery-card").scrollIntoView({block:"center"});
}

async function signedIn(data) {
  $("#access").hidden = true;
  $("#workspace").hidden = $("#logout").hidden = $("#settings").hidden = false;
  $("#identity").textContent = "Signed in as "+data.username;
  showRecovery(data);
  await loadWorkspace(new URLSearchParams(location.search).get("building"));
}

for (const id of ["credentials","recover"]) {
  form("#"+id, async (fields, button) => {
    const payload = {username: fields.username.value, password: fields.password.value};
    if (id === "recover") payload.recovery_code = fields.code.value;
    const action = id === "recover" ? "recover" : button?.value || "login";
    const data = await api("auth/"+action, "POST", payload);
    $("#"+id).reset();
    await signedIn(data);
  });
}
$("#dismiss").onclick = () => {
  $("#recovery-value").textContent = "";
  $("#recovery-card").hidden = true;
};
$("#settings").onclick = () => {
  $("#security").hidden = !$("#security").hidden;
  $("#change-password").reset();
  if (!$("#security").hidden) $("#security").scrollIntoView({block:"center"});
};
form("#change-password", async fields => {
  const data = await api("auth/change-password","POST", {current_password:fields.current.value,new_password:fields.next.value});
  $("#change-password").reset();
  $("#security").hidden = true;
  showRecovery(data);
  notice("Password updated. Save your new recovery code.");
});
for (const action of ["logout", "logout-all"]) {
  on("#"+action, "click", async () => {
    await api("auth/"+action, "POST", {});
    location.replace("/account");
  });
}
$("#building").elements.timezone.value = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
$("#add").onclick = () => $("#new-site").hidden = !$("#new-site").hidden;
form("#building", async fields => {
  const row = await api("buildings", "POST", {name:fields.name.value, timezone:fields.timezone.value});
  fields.name.value = "";
  await loadWorkspace(row.id);
  notice("Building added. Start with a CSV or a single reading.");
});
$("#edit").onclick = () => {
  $("#rename").hidden = !$("#rename").hidden;
  $("#rename").elements.name.value = site.meter;
};
form("#rename", async fields => {
  await api(base(), "PATCH", {name:fields.name.value});
  await loadWorkspace(site.id);
  notice("Building renamed.");
});
on("#my-building","change",selectBuilding);
on("#recent","click",()=>series(false));
on("#future","click",()=>series(true));
$("#range").onchange = updateDownload;
on("#filter","change",()=>historyPage(0));
on("#prev","click",()=>historyPage(historyOffset-pageSize));
on("#next","click",()=>historyPage(historyOffset+pageSize));
for (const mode of ["csv","manual"]) {
  $("#"+mode+"-mode").onclick = () => {
    choose("#csv-mode","#manual-mode",mode==="manual");
    $("#manual").hidden = mode!=="manual";
    $("#upload").hidden = mode==="manual";
  };
}
$("#file").onchange = invalidatePreview;
form("#upload", async () => {
  invalidatePreview();
  const file = $("#file").files[0];
  if (!file || file.size>1048576) throw Error("Choose a CSV file up to 1 MiB.");
  const data = await api(base()+"/imports?preview=true","POST",file,true);
  $("#sample").textContent = number(data.rows)+" readings · "+localTime(data.first.timestamp).replace("T"," ")+
    " to "+localTime(data.last.timestamp).replace("T"," ")+". Check the dates before saving.";
  preview = {file, id:site.id};
  $("#save").disabled = false;
});
on("#save","click",async () => {
  if (!preview || preview.id!==site.id || preview.file!==$("#file").files[0]) return;
  const data = await api(base()+"/imports","POST",preview.file,true);
  await selectBuilding();
  notice(number(data.rows)+" readings saved.");
});
form("#manual",async fields => {
  await api(base()+"/readings/"+site.interval_count,"PUT",{timestamp:fields.time.value,kw:Number(fields.kw.value)});
  await selectBuilding();
  notice("Reading saved.");
});
window.addEventListener("pageshow", e=>{if(e.persisted) location.reload()});
task(async () => {
  const response = await fetch("/api/v1/auth/me");
  if (response.status===401) {
    $("#access").hidden=false;
    return;
  }
  if (!response.ok) throw Error("Account service unavailable. Refresh to retry.");
  await signedIn(await response.json());
});
