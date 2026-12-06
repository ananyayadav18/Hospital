// ---------------------------------------------------------------- tabs
document.querySelectorAll(".navbtn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".navbtn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "patients") loadPatients();
    if (btn.dataset.tab === "resources") loadResources();
    if (btn.dataset.tab === "requests") loadRequestsTab();
    if (btn.dataset.tab === "logs") loadLogs();
  });
});

// ---------------------------------------------------------------- clock
function tickClock() {
  document.getElementById("clock").textContent = new Date().toLocaleTimeString();
}
setInterval(tickClock, 1000);
tickClock();

// ---------------------------------------------------------------- status pill
function setStatus(kind, label) {
  const pill = document.getElementById("systemStatus");
  pill.className = `status-pill status-${kind}`;
  pill.querySelector(".status-label").textContent = label;
}

// ---------------------------------------------------------------- terminal
function logLine(container, html) {
  const div = document.createElement("div");
  div.className = "term-line";
  const time = new Date().toLocaleTimeString();
  div.innerHTML = `<span class="t">[${time}]</span> ${html}`;
  container.prepend(div);
  while (container.children.length > 200) container.removeChild(container.lastChild);
}
const overviewTerm = () => document.getElementById("terminal");

// ---------------------------------------------------------------- overview / RAG
let lastState = null;

function buildCurrentGraph(state) {
  const edges = [];
  state.patients.forEach(p => {
    Object.entries(p.allocation).forEach(([resName, units]) => {
      if (units > 0) edges.push({ from: resName, to: p.name, type: "assignment" });
    });
  });
  state.pendingRequests.forEach(r => {
    edges.push({ from: r.patient_name, to: r.resource_name, type: "request" });
  });
  return edges;
}

async function refreshOverview(deadlockedNames) {
  lastState = await API.getState();
  const edges = buildCurrentGraph(lastState);
  RAG.draw(document.getElementById("ragSvg"), {
    resources: lastState.resources,
    patients: lastState.patients,
    edges,
    deadlocked: new Set(deadlockedNames || []),
  });
}

function showResult(payload, ok) {
  const box = document.getElementById("resultBox");
  box.className = "result-box " + (ok ? "ok" : "bad");
  box.textContent = JSON.stringify(payload, null, 2);
}

document.getElementById("btnRefresh").addEventListener("click", async () => {
  await refreshOverview();
  logLine(overviewTerm(), `State refreshed.`);
});

document.getElementById("btnSafety").addEventListener("click", async () => {
  try {
    const result = await API.runSafety();
    showResult(result, result.safe);
    setStatus(result.safe ? "safe" : "unsafe", result.safe ? "SAFE STATE" : "UNSAFE STATE");
    logLine(overviewTerm(), result.safe
      ? `Safety Algorithm: <span class="ev-GRANTED">SAFE</span> — sequence ${result.safeSequence.join(" → ")}`
      : `Safety Algorithm: <span class="ev-TIMEOUT">UNSAFE</span> — no completion order exists`);
    await refreshOverview();
  } catch (e) { showResult({ error: e.message }, false); }
});

document.getElementById("btnDetect").addEventListener("click", async () => {
  try {
    const result = await API.runDetect();
    showResult(result, !result.deadlocked);
    setStatus(result.deadlocked ? "deadlock" : "safe", result.deadlocked ? "DEADLOCK DETECTED" : "NO DEADLOCK");
    logLine(overviewTerm(), result.deadlocked
      ? `Deadlock Detection: <span class="ev-TIMEOUT">DEADLOCKED</span> — ${result.deadlockedPatients.join(", ")}`
      : `Deadlock Detection: <span class="ev-GRANTED">clear</span> — no cycle in wait-for relation`);
    await refreshOverview(result.deadlocked ? result.deadlockedPatients : []);
  } catch (e) { showResult({ error: e.message }, false); }
});

document.getElementById("btnRecover").addEventListener("click", async () => {
  try {
    const result = await API.runRecover();
    showResult(result, true);
    logLine(overviewTerm(), result.preemptedOrder.length
      ? `Recovery: preempted <span class="ev-WAITING">${result.preemptedOrder.join(", ")}</span> to break the cycle`
      : `Recovery: nothing to preempt — system already deadlock-free`);
    setStatus("safe", "RECOVERED");
    await refreshOverview();
  } catch (e) { showResult({ error: e.message }, false); }
});

// ---------------------------------------------------------------- patients
function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function loadMaxClaimInputs(resources) {
  document.getElementById("maxClaimFields").innerHTML = resources.map(r =>
    `<label>${esc(r.name)} (max ${r.total_units})<input class="max-input" data-res="${esc(r.name)}" type="number" min="0" max="${r.total_units}" value="0" /></label>`
  ).join("");
}

async function loadPatients() {
  const [patients, resources] = await Promise.all([API.getPatients(), API.getResources()]);
  loadMaxClaimInputs(resources);
  document.getElementById("mcPatientSelect").innerHTML = patients.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
  document.getElementById("mcResourceSelect").innerHTML = resources.map(r => `<option value="${esc(r.name)}">${esc(r.name)}</option>`).join("");
  const tbody = document.querySelector("#patientsTable tbody");
  tbody.innerHTML = "";
  patients.forEach(p => {
    const alloc = Object.entries(p.allocation).filter(([, v]) => v > 0)
      .map(([k, v]) => `${k}:${v}`).join(", ") || "—";
    const max = Object.entries(p.max_claims).filter(([, v]) => v > 0)
      .map(([k, v]) => `${k}:${v}`).join(", ") || "—";
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${esc(p.name)}</td><td>${p.age ?? "—"}</td><td>${esc(p.sex) || "—"}</td><td>${p.weight_kg ?? "—"}</td><td>${esc(p.mobile) || "—"}</td><td>${esc(p.address) || "—"}</td><td>${esc(p.condition) || "—"}</td><td>${p.priority}</td><td>${alloc}</td><td>${max}</td><td><button class="link-btn del-btn" data-id="${p.id}">delete</button></td>`;
    tbody.appendChild(tr);
  });
  tbody.querySelectorAll(".del-btn").forEach(btn => btn.addEventListener("click", async () => {
    if (!confirm("Delete this patient? Any resources they hold will be returned.")) return;
    try { await API.deletePatient(btn.dataset.id); await loadPatients(); }
    catch (err) { alert(err.message); }
  }));
}

document.getElementById("patientForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    await API.addPatient({
      name: fd.get("name"),
      age: Number(fd.get("age")),
      sex: fd.get("sex"),
      weight_kg: Number(fd.get("weight_kg")),
      mobile: fd.get("mobile"),
      address: fd.get("address"),
      condition: fd.get("condition"),
      priority: Number(fd.get("priority")),
      max_claims: Object.fromEntries(
        [...e.target.querySelectorAll(".max-input")]
          .map(i => [i.dataset.res, Number(i.value)]).filter(([, v]) => v > 0)
      ),
    });
    e.target.reset();
    await loadPatients();
  } catch (err) {
    alert("Could not admit patient: " + err.message);
  }
});

// ---------------------------------------------------------------- resources
async function loadResources() {
  const resources = await API.getResources();
  const tbody = document.querySelector("#resourcesTable tbody");
  tbody.innerHTML = "";
  resources.forEach(r => {
    const inUse = r.total_units - r.available_units;
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${r.name}</td><td>${r.total_units}</td><td>${r.available_units}</td><td>${inUse}</td><td><button class="link-btn del-btn" data-id="${r.id}">delete</button></td>`;
    tbody.appendChild(tr);
  });
  tbody.querySelectorAll(".del-btn").forEach(btn => btn.addEventListener("click", async () => {
    if (!confirm("Delete this resource type?")) return;
    try { await API.deleteResource(btn.dataset.id); await loadResources(); }
    catch (err) { alert(err.message); }
  }));
}

document.getElementById("resourceForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  await API.addResource({ name: fd.get("name"), total_units: Number(fd.get("total_units")) });
  e.target.reset();
  await loadResources();
});

// ---------------------------------------------------------------- requests
function statusBadge(status) {
  return `<span class="badge badge-${status}">${status}</span>`;
}

async function loadRequestsTab() {
  const [requests, patients, resources] = await Promise.all([
    API.getRequests(), API.getPatients(), API.getResources(),
  ]);

  const patientSelect = document.getElementById("reqPatientSelect");
  patientSelect.innerHTML = patients.map(p => `<option value="${p.id}">${p.name}</option>`).join("");
  const resourceSelect = document.getElementById("reqResourceSelect");
  resourceSelect.innerHTML = resources.map(r => `<option value="${r.name}">${r.name}</option>`).join("");

  const tbody = document.querySelector("#requestsTable tbody");
  tbody.innerHTML = "";
  requests.forEach(r => {
    const tr = document.createElement("tr");
    const runBtn = r.status === "pending"
      ? `<button class="link-btn" data-id="${r.id}">run banker's algorithm</button> | ` : "";
    const actionCell = runBtn + `<button class="link-btn del-btn" data-id="${r.id}">delete</button>`;
    tr.innerHTML = `<td>${r.id}</td><td>${r.patient_name}</td><td>${r.resource_name}</td><td>${r.units}</td><td>${statusBadge(r.status)}</td><td>${r.reason || "—"}</td><td>${actionCell}</td>`;
    tbody.appendChild(tr);
  });

  tbody.querySelectorAll(".del-btn").forEach(btn => btn.addEventListener("click", async () => {
    try { await API.deleteRequest(btn.dataset.id); await loadRequestsTab(); }
    catch (err) { alert(err.message); }
  }));

  tbody.querySelectorAll(".link-btn:not(.del-btn)").forEach(btn => {
    btn.addEventListener("click", async () => {
      const result = await API.fulfillRequest(btn.dataset.id);
      logLine(overviewTerm(), result.granted
        ? `Request #${btn.dataset.id}: <span class="ev-GRANTED">GRANTED</span> — ${result.reason}`
        : `Request #${btn.dataset.id}: <span class="ev-TIMEOUT">DENIED</span> — ${result.reason}`);
      await loadRequestsTab();
    });
  });
}

document.getElementById("requestForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  await API.createRequest({
    patient_id: Number(fd.get("patient_id")),
    resource: fd.get("resource"),
    units: Number(fd.get("units")),
  });
  await loadRequestsTab();
});

document.getElementById("maxClaimForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    await API.setMaxClaim(fd.get("patient_id"), {
      resource: fd.get("resource"),
      max_units: Number(fd.get("max_units")),
    });
    await loadPatients();
  } catch (err) { alert("Could not save max claim: " + err.message); }
});

// ---------------------------------------------------------------- deadlock demo
document.getElementById("btnDemo").addEventListener("click", async () => {
  try {
    await API.createDeadlockDemo();
    logLine(overviewTerm(), `Deadlock demo created: Demo_Patient_A holds X, waits for Y; Demo_Patient_B holds Y, waits for X. Now click <b>Detect Deadlock</b>.`);
    setStatus("unsafe", "DEMO CREATED");
    await refreshOverview();
  } catch (e) { showResult({ error: e.message }, false); }
});

document.getElementById("btnClearDemo").addEventListener("click", async () => {
  try {
    await API.clearDeadlockDemo();
    logLine(overviewTerm(), `Demo data cleared.`);
    setStatus("safe", "SAFE STATE");
    await refreshOverview();
  } catch (e) { showResult({ error: e.message }, false); }
});

// ---------------------------------------------------------------- concurrency demo
document.getElementById("concurrencyForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const body = {
    resources: [fd.get("resourceName")],
    capacity: [Number(fd.get("capacity"))],
    timeoutMillis: 5000,
    patients: [
      { name: "Patient_A", amount: [1], holdMillis: Number(fd.get("holdA")), priority: 1 },
      { name: "Patient_B", amount: [1], holdMillis: Number(fd.get("holdB")), priority: 2 },
    ],
  };
  const log = document.getElementById("concurrencyLog");
  log.innerHTML = "";
  logLine(log, `Launching 2 real OS threads contending for ${body.resources[0]} (capacity ${body.capacity[0]})…`);
  try {
    const result = await API.runConcurrency(body);
    result.log.forEach(ev => {
      logLine(log, `+${ev.t}ms <b>${ev.patient}</b> <span class="ev-${ev.event}">${ev.event}</span> — ${ev.detail}`);
    });
  } catch (err) {
    logLine(log, `<span class="ev-TIMEOUT">error:</span> ${err.message}`);
  }
});

// ---------------------------------------------------------------- logs
async function loadLogs() {
  const logs = await API.getLogs();
  const tbody = document.querySelector("#logsTable tbody");
  tbody.innerHTML = "";
  logs.forEach(l => {
    const tr = document.createElement("tr");
    const summary = l.run_type === "safety" ? (l.output_json.safe ? "safe" : "unsafe")
      : l.run_type === "detect" ? (l.output_json.deadlocked ? "deadlocked" : "clear")
      : l.run_type === "recover" ? `preempted: ${(l.output_json.preemptedOrder || []).join(", ") || "none"}`
      : l.run_type === "request" ? (l.output_json.granted ? "granted" : "denied")
      : "completed";
    tr.innerHTML = `<td>${l.id}</td><td>${l.run_type}</td><td>${l.created_at}</td><td>${summary}</td>`;
    tbody.appendChild(tr);
  });
}

// ---------------------------------------------------------------- init
(async function init() {
  await refreshOverview();
  logLine(overviewTerm(), "Dashboard connected to backend.");
})();
