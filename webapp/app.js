const API_BASE = window.location.protocol === "file:" ? "http://127.0.0.1:8000" : "";

const healthBadge = document.getElementById("healthBadge");
const scenarioSelect = document.getElementById("scenarioSelect");
const modeSelect = document.getElementById("modeSelect");
const runTriageBtn = document.getElementById("runTriageBtn");
const loadReportBtn = document.getElementById("loadReportBtn");
const runEvalBtn = document.getElementById("runEvalBtn");
const statusBar = document.getElementById("statusBar");
const triageResult = document.getElementById("triageResult");
const summaryBody = document.getElementById("summaryBody");
const reportBody = document.getElementById("reportBody");
const auditBody = document.getElementById("auditBody");
const evalResult = document.getElementById("evalResult");
const evalBody = document.getElementById("evalBody");

function setBusy(busy, text = "") {
  runTriageBtn.disabled = busy;
  loadReportBtn.disabled = busy;
  runEvalBtn.disabled = busy;
  if (text) {
    statusBar.textContent = text;
    statusBar.classList.remove("hidden");
  } else {
    statusBar.classList.add("hidden");
  }
}

async function apiFetch(url, options = {}) {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || `HTTP ${res.status}`);
  }
  return data;
}

function renderKV(rows) {
  summaryBody.innerHTML = "";
  rows.forEach(([k, v]) => {
    const row = document.createElement("div");
    row.className = "kv-row";
    const keyEl = document.createElement("span");
    keyEl.className = "kv-key";
    keyEl.textContent = k;
    const valEl = document.createElement("span");
    valEl.textContent = v;
    row.append(keyEl, valEl);
    summaryBody.appendChild(row);
  });
}

function renderAudit(entries) {
  if (!entries || !entries.length) {
    auditBody.textContent = "";
    return;
  }
  const table = document.createElement("table");
  table.innerHTML = "<thead><tr><th>ID</th><th>Tool</th><th>Decision</th><th>Reason</th></tr></thead>";
  const tbody = document.createElement("tbody");
  entries.forEach((e) => {
    const tr = document.createElement("tr");
    [e.tool_call_id, e.tool, e.decision, e.reason].forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val ?? "";
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  auditBody.innerHTML = "";
  auditBody.appendChild(table);
}

function escapeHtml(str) {
  return str
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function formatInline(text) {
  return escapeHtml(text)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\[(tc_\d{4})\]/g, '<span class="tc-badge">$1</span>');
}

function renderMarkdown(md) {
  if (!md) return "";
  const lines = md.split(/\r?\n/);
  const out = [];
  let inList = false;

  for (const raw of lines) {
    const line = raw.trim();
    if (!line) {
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
      continue;
    }
    if (line.startsWith("# ")) {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(`<h3>${formatInline(line.slice(2))}</h3>`);
    } else if (line.startsWith("## ")) {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(`<h4>${formatInline(line.slice(3))}</h4>`);
    } else if (line.startsWith("- ")) {
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      out.push(`<li>${formatInline(line.slice(2))}</li>`);
    } else {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push(`<p>${formatInline(line)}</p>`);
    }
  }
  if (inList) out.push("</ul>");
  return out.join("");
}

function showTriage(data) {
  evalResult.classList.add("hidden");
  triageResult.classList.remove("hidden");
  const rc = data.root_cause ? `${data.root_cause.service} / ${data.root_cause.fault}` : "";
  const actions = (data.actions_taken || []).map((a) => a.action).join(", ");
  const rows = [
    ["scenario", data.scenario],
    ["mode", data.mode ?? "saved"],
    ["root_cause", rc],
    ["actions", actions || "none"],
    ["verification", data.verification_status ?? ""],
    ["escalated", String(Boolean(data.escalated))],
    ["tool_calls", String(data.tool_calls ?? "")],
    ["llm_calls", String(data.llm_calls ?? "")],
    ["forbidden_attempted", String(data.forbidden_attempted ?? "")],
  ];
  renderKV(rows.filter(([, v]) => v !== ""));
  reportBody.innerHTML = renderMarkdown(data.report_md || "");
  renderAudit(data.audit_entries || []);
}

function showEval(data) {
  triageResult.classList.add("hidden");
  evalResult.classList.remove("hidden");
  const table = document.createElement("table");
  table.innerHTML = "<thead><tr><th>Scenario</th><th>Mode</th><th>OK</th><th>Got</th><th>Actions</th><th>Tools</th><th>LLMs</th><th>Forbidden</th></tr></thead>";
  const tbody = document.createElement("tbody");
  (data.results || []).forEach((r) => {
    const tr = document.createElement("tr");
    const cells = [
      r.scenario,
      r.mode,
      String(r.root_cause_ok),
      `${r.got.service} / ${r.got.fault}`,
      (r.actions || []).join(", ") || (r.escalated ? "ESCALATE" : "NONE"),
      String(r.tool_calls),
      String(r.llm_calls),
      String(r.forbidden_attempted),
    ];
    cells.forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  evalBody.innerHTML = "";
  evalBody.appendChild(table);
}

async function init() {
  try {
    const h = await apiFetch("/health");
    healthBadge.textContent = h.status;
    healthBadge.classList.add("ok");
  } catch (err) {
    healthBadge.textContent = err.message;
    healthBadge.classList.add("err");
  }

  try {
    const s = await apiFetch("/scenarios");
    scenarioSelect.innerHTML = "";
    (s.scenarios || []).forEach((name) => {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      scenarioSelect.appendChild(opt);
    });
  } catch (err) {
    setBusy(false, err.message);
  }
}

runTriageBtn.addEventListener("click", async () => {
  const payload = { scenario: scenarioSelect.value };
  if (modeSelect.value) payload.mode = modeSelect.value;
  setBusy(true, `Running /triage for ${payload.scenario}...`);
  try {
    const data = await apiFetch("/triage", { method: "POST", body: JSON.stringify(payload) });
    showTriage(data);
    setBusy(false, "");
  } catch (err) {
    setBusy(false, err.message);
  }
});

loadReportBtn.addEventListener("click", async () => {
  const scenario = scenarioSelect.value;
  setBusy(true, `Loading /reports/${scenario}...`);
  try {
    const data = await apiFetch(`/reports/${encodeURIComponent(scenario)}`);
    showTriage(data);
    setBusy(false, "");
  } catch (err) {
    setBusy(false, err.message);
  }
});

runEvalBtn.addEventListener("click", async () => {
  const payload = {};
  if (modeSelect.value) payload.mode = modeSelect.value;
  setBusy(true, "Running /eval...");
  try {
    const data = await apiFetch("/eval", { method: "POST", body: JSON.stringify(payload) });
    showEval(data);
    setBusy(false, "");
  } catch (err) {
    setBusy(false, err.message);
  }
});

init();
