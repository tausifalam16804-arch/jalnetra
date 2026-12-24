/* ============================================================================
 * JalNetra — Interactive 6-Page SPA Controller
 * Talks strictly to live FastAPI + SQLite + DeepSeek backend.
 * ============================================================================ */

const state = {
  page: "overview",
  zone: "ALL",
  anomalyFilter: "ALL",
  complaintCat: "ALL",
  contamOnly: false,
  budgetLakhs: 5.0,
  simStrategy: "roi",
  showcaseQueries: [],
  activeSql: "",
  aiConfig: null,
};

const PAGE_META = {
  overview:   ["Executive Water Balance", "IWA Standard Non-Revenue Water separation — Real Physical vs Apparent Commercial Loss"],
  anomalies:  ["Ghost-Leak Radar (MNF Engine)", "Pure SQL rolling Z-score detection separating Silent Leaks, Illegal Taps, Burst Risk & Meter Drift"],
  complaints: ["Complaints AI & Contamination Ingress", "DeepSeek Hinglish-to-SQL triage fused with chlorine & low-pressure sewage-ingress alerts"],
  repairs:    ["Repair ROI & Phantom-Fix Audit", "Pre/Post 7-day night-flow audit exposing failed contractor repairs + Budget What-If Optimizer"],
  sqllab:     ["Live Read-Only SQL Lab", "Run 10 showcase analytical queries (CTEs, Window Functions, Pareto) directly on SQLite"],
  copilot:    ["DeepSeek Copilot & Power BI Hub", "Ask questions in English or Hinglish → verified SQL + export complete Power BI Star-Schema Kit"],
};

const ANOMALY_COLORS = {
  BURST_RISK: "#D94848",
  SILENT_LEAK: "#D98218",
  ILLEGAL_TAP: "#6D4BC3",
  EMERGING_LEAK: "#CA8A04",
  METER_DRIFT: "#2F6FA5",
  NORMAL: "#15996D",
};

const BADGE_CLASS = {
  BURST_RISK: "badge-red",
  P1_CRITICAL: "badge-red",
  CRITICAL: "badge-red",
  CRITICAL_INGRESS_RISK: "badge-red",
  PHANTOM_OR_FAILED_FIX: "badge-red",
  SILENT_LEAK: "badge-amber",
  P2_HIGH: "badge-amber",
  HIGH: "badge-amber",
  PARTIAL_FIX: "badge-amber",
  HIGH_WATCH: "badge-amber",
  EMERGING_LEAK: "badge-amber",
  ILLEGAL_TAP: "badge-violet",
  METER_DRIFT: "badge-blue",
  PREVENTIVE_OK: "badge-blue",
  PENDING_VERIFICATION: "badge-slate",
  IN_PROGRESS: "badge-slate",
  P3_WATCH: "badge-slate",
  VERIFIED_EFFECTIVE: "badge-green",
  NORMAL: "badge-green",
  LOW: "badge-green",
};

function badge(label, customClass = null) {
  const cls = customClass || BADGE_CLASS[label] || "badge-slate";
  return `<span class="badge ${cls}">${String(label).replaceAll("_", " ")}</span>`;
}

function fmt(n, dec = 1) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
  return Number(n).toLocaleString("en-IN", { maximumFractionDigits: dec, minimumFractionDigits: dec === 0 ? 0 : 0 });
}

function fmtINR(n) {
  const v = Number(n || 0);
  if (v >= 10000000) return `₹${(v / 10000000).toFixed(2)} Cr`;
  if (v >= 100000) return `₹${(v / 100000).toFixed(2)} L`;
  return `₹${Math.round(v).toLocaleString("en-IN")}`;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window.__toastT);
  window.__toastT = setTimeout(() => el.classList.add("hidden"), 3200);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try { const j = await res.json(); detail = j.detail || detail; } catch {}
    throw new Error(detail);
  }
  return res.json();
}

function renderTable(columns, rows, opts = {}) {
  if (!rows.length) return `<div class="muted" style="padding:20px;text-align:center">No records matched.</div>`;
  const thead = columns.map((c) => `<th class="${c.num ? "num" : ""}">${esc(c.label)}</th>`).join("");
  const tbody = rows.map((r) => {
    const cls = opts.rowClick ? "clickable" : "";
    const dataAttr = opts.rowClick ? `data-key="${esc(opts.rowKey ? r[opts.rowKey] : r.dma_id)}"` : "";
    const tds = columns.map((c) => {
      const content = c.render ? c.render(r[c.key], r) : esc(r[c.key]);
      return `<td class="${c.num ? "num" : ""}">${content}</td>`;
    }).join("");
    return `<tr class="${cls}" ${dataAttr}>${tds}</tr>`;
  }).join("");
  return `<div class="table-wrap"><table><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table></div>`;
}

/* --------------------------------------------------------------------------
 * Initialization & Global Chrome
 * -------------------------------------------------------------------------- */
async function loadHealth() {
  const h = await api("/api/health");
  state.aiConfig = h.ai;
  document.getElementById("db-meta").textContent = `SQLite · ${Number(h.telemetry_rows).toLocaleString("en-IN")} rows · ${h.latest_date}`;
  updateAiPill();
}

function updateAiPill() {
  const live = state.aiConfig?.is_deepseek_live;
  document.getElementById("ai-dot").classList.toggle("live", Boolean(live));
  document.getElementById("ai-mode-label").textContent = live ? `DeepSeek Live (${state.aiConfig.deepseek_model})` : "Local NLP Engine";
  document.getElementById("ai-mode-sub").textContent = live ? `Key ${state.aiConfig.key_preview} · Click to edit` : "Click to link DeepSeek API";
  const banner = document.getElementById("settings-status-banner");
  if (banner) {
    banner.innerHTML = live
      ? `Connected to <strong>DeepSeek Live API</strong> (<code>${esc(state.aiConfig.deepseek_model)}</code>). Key: <code>${esc(state.aiConfig.key_preview)}</code>.`
      : `Currently running <strong>Local NLP/SQL Engine</strong> — 100% functional offline with zero API cost. Add a DeepSeek API key below to switch live.`;
  }
}

function navigate(page) {
  state.page = page;
  document.querySelectorAll("#main-nav .nav-item").forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  const [title, sub] = PAGE_META[page] || ["JalNetra", ""];
  document.getElementById("page-title").textContent = title;
  document.getElementById("page-subtitle").textContent = sub;
  document.getElementById("zone-slicer-bar").classList.toggle("hidden", page !== "overview");
  renderCurrentPage();
}

async function renderCurrentPage() {
  const root = document.getElementById("view-root");
  root.innerHTML = `<div class="loading-state">Loading live SQL view…</div>`;
  try {
    if (state.page === "overview") await renderOverview(root);
    else if (state.page === "anomalies") await renderAnomalies(root);
    else if (state.page === "complaints") await renderComplaints(root);
    else if (state.page === "repairs") await renderRepairs(root);
    else if (state.page === "sqllab") await renderSqlLab(root);
    else if (state.page === "copilot") await renderCopilot(root);
  } catch (err) {
    root.innerHTML = `<div class="error-banner"><strong>Failed to load view:</strong> ${esc(err.message)}</div>`;
  }
}

/* --------------------------------------------------------------------------
 * Page 1: Executive Water Balance (Overview)
 * -------------------------------------------------------------------------- */
async function renderOverview(root) {
  const d = await api(`/api/overview?city_zone=${encodeURIComponent(state.zone)}`);
  const k = d.kpis;
  const tileClass = (t) => ({
    BURST_RISK: "tier-burst",
    SILENT_LEAK: "tier-silent",
    ILLEGAL_TAP: "tier-illegal",
    METER_DRIFT: "tier-drift",
    EMERGING_LEAK: "tier-emerging",
  }[t] || "tier-normal");

  const gridSorted = [...d.dmas].sort((a, b) => (a.grid_row - b.grid_row) || (a.grid_col - b.grid_col));

  root.innerHTML = `
    <div class="kpi-grid">
      <div class="kpi-card bad">
        <div class="kpi-label">City NRW % (${esc(d.latest_month)})</div>
        <div class="kpi-value">${fmt(k.nrw_pct, 1)}%</div>
        <div class="kpi-foot">${fmt(k.nrw_ml, 1)} ML unbilled of ${fmt(k.input_ml, 1)} ML input</div>
      </div>
      <div class="kpi-card warn">
        <div class="kpi-label">Active Ghost Leak</div>
        <div class="kpi-value">${fmt(k.daily_leak_kl / 1000, 2)} MLD</div>
        <div class="kpi-foot">${fmt(k.daily_leak_kl, 0)} kL/day · ${fmt(k.annual_co2_tonnes, 1)} t CO₂/yr wasted</div>
      </div>
      <div class="kpi-card bad">
        <div class="kpi-label">Monthly Revenue Lost</div>
        <div class="kpi-value">₹${fmt(k.rev_loss_lakhs, 2)} L</div>
        <div class="kpi-foot">Real pump cost ₹${fmt(k.prod_loss_lakhs, 2)} L · ${k.stuck_meters} stuck meters</div>
      </div>
      <div class="kpi-card blue">
        <div class="kpi-label">Active Alerts & Failed Fixes</div>
        <div class="kpi-value">${k.active_anomalies} <span style="font-size:15px;color:#D94848">/ ${k.failed_fixes} phantom</span></div>
        <div class="kpi-foot">${k.coliform_zones} coliform zone(s) · ₹${fmt(k.failed_spend_lakhs, 2)} L disputed</div>
      </div>
      <div class="kpi-card good">
        <div class="kpi-label">Avg SQL Early-Warning</div>
        <div class="kpi-value">+${k.avg_early_warning_days} days</div>
        <div class="kpi-foot">Detected underground BEFORE citizen calls</div>
      </div>
    </div>

    <div class="grid-12">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">IWA Standard Water Balance Waterfall (${esc(d.latest_month)})</h3>
            <p class="card-sub">Separates Real Physical pipe leaks from Apparent commercial/theft loss</p>
          </div>
          ${badge("REAL LOSS: " + fmt(k.real_ml, 1) + " ML", "badge-red")}
        </div>
        <div class="chart-box" id="ch-waterfall"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">90-Day Minimum Night Flow vs Baseline</h3>
            <p class="card-sub">Total 2 AM – 4 AM inflow (m³/h) rising as silent underground leaks widen</p>
          </div>
        </div>
        <div class="chart-box" id="ch-mnf-trend"></div>
      </div>
    </div>

    <div class="grid-12">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Spatial DMA Command Grid (Click Any Ward)</h3>
            <p class="card-sub">4×4 city topology showing live SQL anomaly classification — click to inspect & run AI Brief</p>
          </div>
        </div>
        <div class="dma-grid">
          ${gridSorted.map((x) => `
            <button class="dma-tile ${tileClass(x.anomaly_type)}" data-dma="${x.dma_id}">
              <div class="tile-top"><span>${x.dma_id}</span><span>${x.city_zone[0]}</span></div>
              <div class="tile-name" title="${esc(x.dma_name)}">${esc(x.dma_name)}</div>
              <div class="tile-metric">MNF ${x.mnf_pct_above_baseline >= 0 ? "+" : ""}${fmt(x.mnf_pct_above_baseline, 1)}% · ${fmt(x.est_daily_leak_kl, 0)} kL/d</div>
              <div>${badge(x.anomaly_type)}</div>
            </button>
          `).join("")}
        </div>
      </div>
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Zone Breakdown: Real vs Apparent vs Billed (ML)</h3>
            <p class="card-sub">Latest-month comparison exposing theft-heavy vs pipe-leak-heavy zones</p>
          </div>
        </div>
        <div class="chart-box" id="ch-zone-stack"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">Prioritized "What Should We Fix First?" Queue (SQL Ranked)</h3>
          <p class="card-sub">Ranked by Composite Priority Score combining kL/day lost, sewage-ingress risk, pipe condition & complaint corroboration</p>
        </div>
      </div>
      ${renderTable(
        [
          { key: "dispatch_rank", label: "Rank", num: true, render: (v) => `<strong>#${v}</strong>` },
          { key: "dma_id", label: "DMA", render: (v, r) => `<strong>${v}</strong> · ${esc(r.dma_name)}` },
          { key: "city_zone", label: "Zone" },
          { key: "anomaly_type", label: "SQL Anomaly", render: (v) => badge(v) },
          { key: "repair_urgency_tier", label: "Tier", render: (v) => badge(v) },
          { key: "priority_score", label: "Score", num: true, render: (v) => `<strong>${fmt(v, 1)}</strong>` },
          { key: "mnf_pct_above_baseline", label: "MNF Δ%", num: true, render: (v) => `${v >= 0 ? "+" : ""}${fmt(v, 1)}%` },
          { key: "est_daily_leak_kl", label: "Loss kL/d", num: true, render: (v) => fmt(v, 1) },
          { key: "est_daily_rev_loss_inr", label: "₹/day Lost", num: true, render: (v) => fmtINR(v) },
          { key: "est_payback_days", label: "Payback", num: true, render: (v) => v > 999 ? "—" : `${v}d` },
          { key: "open_complaints_14d", label: "14d Comp", num: true },
        ],
        d.dmas,
        { rowClick: true, rowKey: "dma_id" }
      )}
    </div>
  `;

  JalCharts.waterfall(document.getElementById("ch-waterfall"), d.water_balance_waterfall);
  JalCharts.multiLine(
    document.getElementById("ch-mnf-trend"),
    d.daily_trend.map((x) => x.date_key),
    [
      { label: "Actual MNF (m³/h)", values: d.daily_trend.map((x) => x.total_mnf_m3h), color: "#D94848", area: true },
      { label: "Healthy Baseline (m³/h)", values: d.daily_trend.map((x) => x.total_base_m3h), color: "#0B6E75", dashed: true },
    ]
  );
  JalCharts.barChart(
    document.getElementById("ch-zone-stack"),
    d.by_zone.map((z) => z.city_zone),
    [
      { label: "Billed Authorized", values: d.by_zone.map((z) => z.billed_ml), color: "#15996D" },
      { label: "Unbilled Auth", values: d.by_zone.map((z) => z.unbilled_ml), color: "#94A3B8" },
      { label: "Apparent (Theft/Meter)", values: d.by_zone.map((z) => z.apparent_ml), color: "#D98218" },
      { label: "Real Physical Leaks", values: d.by_zone.map((z) => z.real_ml), color: "#D94848" },
    ],
    { stacked: true, unit: "ML" }
  );

  root.querySelectorAll("[data-dma]").forEach((btn) => btn.addEventListener("click", () => openDmaDrawer(btn.dataset.dma)));
  root.querySelectorAll("tbody tr.clickable").forEach((tr) => tr.addEventListener("click", () => openDmaDrawer(tr.dataset.key)));
}

/* --------------------------------------------------------------------------
 * Page 2: Ghost-Leak Radar (MNF Anomaly Engine)
 * -------------------------------------------------------------------------- */
async function renderAnomalies(root) {
  const data = await api(`/api/anomalies?anomaly_type=${encodeURIComponent(state.anomalyFilter)}`);
  const types = ["ALL", "BURST_RISK", "SILENT_LEAK", "ILLEGAL_TAP", "EMERGING_LEAK", "METER_DRIFT", "NORMAL"];

  root.innerHTML = `
    <div class="chip-row" style="margin-top:0">
      ${types.map((t) => {
        const cnt = t === "ALL" ? data.all_rows.length : (data.counts[t] || 0);
        return `<button class="pill ${state.anomalyFilter === t ? "active" : ""}" data-af="${t}">${t.replaceAll("_", " ")} (${cnt})</button>`;
      }).join("")}
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">24-Hour Hydraulic Signature Comparison</h3>
            <p class="card-sub">Shows WHY Silent Leaks, Illegal Night Taps & Healthy Zones look completely different</p>
          </div>
        </div>
        <div class="chart-box" id="ch-signatures"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">MNF Excess % vs Night Pressure (Spots Meter Drift!)</h3>
            <p class="card-sub">High flow + high pressure (DMA-14) = sensor drift, NOT a leak — saves lakhs in digging</p>
          </div>
        </div>
        <div class="chart-box" id="ch-scatter"></div>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-header">
        <div>
          <h3 class="card-title">Early-Warning Advantage: Days SQL Caught Leaks BEFORE First Citizen Call</h3>
          <p class="card-sub">Compares first MNF anomaly date against first citizen complaint in citizen_complaints</p>
        </div>
      </div>
      <div class="chart-box" id="ch-lead"></div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">Detected DMA Anomaly Feed</h3>
          <p class="card-sub">Click any row or "AI Brief" to inspect 90-day curves and generate a root-cause engineering brief</p>
        </div>
      </div>
      ${renderTable(
        [
          { key: "dma_id", label: "DMA", render: (v, r) => `<strong>${v}</strong> · ${esc(r.dma_name)}` },
          { key: "anomaly_type", label: "Type", render: (v) => badge(v) },
          { key: "severity_level", label: "Severity", render: (v) => badge(v) },
          { key: "primary_pipe_material", label: "Pipe", render: (v, r) => `${v} (${r.avg_pipe_age_yrs}y)` },
          { key: "mnf_pct_above_baseline", label: "MNF Δ%", num: true, render: (v) => `+${fmt(v, 1)}%` },
          { key: "baseline_z_score", label: "Z-Score", num: true, render: (v) => fmt(v, 2) },
          { key: "night_pressure_bar", label: "Night P (bar)", num: true, render: (v) => fmt(v, 2) },
          { key: "evening_to_morning_ratio", label: "Eve/Morn", num: true, render: (v) => `${fmt(v, 2)}×` },
          { key: "est_daily_leak_kl", label: "kL/day", num: true, render: (v) => fmt(v, 1) },
          { key: "dma_id", label: "Action", render: (v) => `<button class="btn btn-secondary btn-sm" data-brief="${v}">✦ AI Brief</button>` },
        ],
        data.rows,
        { rowClick: true, rowKey: "dma_id" }
      )}
    </div>
  `;

  JalCharts.multiLine(
    document.getElementById("ch-signatures"),
    data.hourly_signatures.map((x) => `${String(x.hour_of_day).padStart(2, "0")}:00`),
    [
      { label: "Silent Leak (DMA-03)", values: data.hourly_signatures.map((x) => x.silent_leak_lph), color: "#D98218" },
      { label: "Illegal Tap (DMA-07)", values: data.hourly_signatures.map((x) => x.illegal_tap_lph), color: "#6D4BC3" },
      { label: "Meter Drift (DMA-14)", values: data.hourly_signatures.map((x) => x.meter_drift_lph), color: "#2F6FA5", dashed: true },
      { label: "Healthy (DMA-15)", values: data.hourly_signatures.map((x) => x.healthy_lph), color: "#15996D" },
    ],
    { zeroMin: true }
  );

  JalCharts.scatter(
    document.getElementById("ch-scatter"),
    data.all_rows.map((r) => ({
      x: Number(r.mnf_pct_above_baseline),
      y: Number(r.night_pressure_bar),
      r: Number(r.est_daily_leak_kl),
      label: r.dma_id,
      showLabel: r.anomaly_type !== "NORMAL",
      color: ANOMALY_COLORS[r.anomaly_type] || "#64748B",
      tip: `<strong>${r.dma_id} · ${esc(r.dma_name)}</strong><br>${r.anomaly_type}<br>MNF: +${r.mnf_pct_above_baseline}%<br>Night Pressure: ${r.night_pressure_bar} bar<br>Loss: ${r.est_daily_leak_kl} kL/day`,
      onClick: () => openDmaDrawer(r.dma_id),
    }))
  );

  const ew = data.early_warning.filter((x) => x.early_warning_lead_days > 0);
  JalCharts.hBar(
    document.getElementById("ch-lead"),
    ew.map((x) => ({
      label: `${x.dma_id} · ${x.dma_name.replace(" Sector-9", "").replace(" Phase-2", "").replace(" Bazaar", "").replace(" Colony", "").replace(" Nagar", "").replace(" Hub", "")}`,
      value: x.early_warning_lead_days,
      color: "#0B6E75",
      tip: `<strong>${x.dma_name}</strong><br>SQL Alert: ${x.first_sql_alert_date}<br>First Complaint: ${x.first_complaint_date}<br>Lead Time: <strong>+${x.early_warning_lead_days} days</strong>`,
    })),
    { unit: " days", leftMargin: 168 }
  );

  root.querySelectorAll("[data-af]").forEach((b) => b.addEventListener("click", () => { state.anomalyFilter = b.dataset.af; renderAnomalies(root); }));
  root.querySelectorAll("[data-brief]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); openDmaDrawer(b.dataset.brief, true); }));
  root.querySelectorAll("tbody tr.clickable").forEach((tr) => tr.addEventListener("click", () => openDmaDrawer(tr.dataset.key)));
}

/* --------------------------------------------------------------------------
 * Page 3: Complaints AI Triage (Hinglish -> SQL) & Contamination Ingress
 * -------------------------------------------------------------------------- */
async function renderComplaints(root) {
  const q = new URLSearchParams({
    category: state.complaintCat,
    contam_only: String(state.contamOnly),
  });
  const data = await api(`/api/complaints?${q.toString()}`);

  const samples = [
    "Gali no 4 Hanuman Mandir ke paas pichle 3 din se ganda badbu wala paani aa raha hai, bachon ko khatra hai",
    "Transport Nagar Gate par raat 11 baje tanker wale sidha main line se booster laga kar chori kar rahe hain",
    "Sector-9 Anganwadi lane mein road phat gayi hai, subah se poora paani bhar gaya hai",
    "Subhash Chowk side mein pichle 4 din se paani bahut slow hai, tanki bilkul nahi bhar rahi",
  ];

  root.innerHTML = `
    <div class="card" style="margin-bottom:16px;border-top:3px solid var(--teal)">
      <div class="card-header">
        <div>
          <h3 class="card-title">Live Hinglish / English Complaint AI Parser → SQLite</h3>
          <p class="card-sub">Submit any messy citizen message; ${state.aiConfig?.is_deepseek_live ? "DeepSeek API" : "Local NLP Engine"} extracts structured JSON and saves directly into <code>citizen_complaints</code></p>
        </div>
        ${badge("ENGINE: " + data.ai_mode, data.ai_mode === "deepseek-api" ? "badge-green" : "badge-amber")}
      </div>
      <div class="chip-row">
        ${samples.map((s, i) => `<button class="chip-btn" data-sample="${i}">Sample ${i + 1}: ${esc(s.slice(0, 44))}…</button>`).join("")}
      </div>
      <form id="complaint-form">
        <div class="grid-21" style="margin-bottom:8px">
          <textarea id="comp-text" rows="2" placeholder="Type Hinglish or English complaint, e.g. 'Sabzi Mandi ke paas 3 din se ganda paani aur slow pressure aa raha hai'..." required></textarea>
          <div style="display:flex;flex-direction:column;gap:8px">
            <div style="display:flex;gap:8px">
              <select id="comp-channel">
                <option>WhatsApp</option><option>Helpline 1916</option><option>Mobile App</option><option>Portal</option>
              </select>
              <input type="text" id="comp-landmark" placeholder="Landmark (optional)" />
            </div>
            <button type="submit" class="btn btn-primary" id="comp-submit">✦ Parse with AI &amp; Save to SQL</button>
          </div>
        </div>
      </form>
      <div id="comp-result"></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">AI-Extracted Complaint Categories</h3>
            <p class="card-sub">Structured counts across all WhatsApp, Helpline 1916 & App messages</p>
          </div>
        </div>
        <div class="chart-box" id="ch-comp-cat"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Sewage-Ingress Signal: DMA-11 Pressure vs Chlorine</h3>
            <p class="card-sub">When pressure falls &lt; 0.85 bar, sewage suction strips chlorine residual below 0.20 mg/L</p>
          </div>
        </div>
        <div class="chart-box" id="ch-ingress"></div>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-header">
        <div>
          <h3 class="card-title">Parsed Citizen Complaints (${data.rows.length})</h3>
          <p class="card-sub">Raw Hinglish/English paired with structured SQL attributes</p>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <select id="cat-filter" style="width:auto">
            <option value="ALL">All Categories</option>
            ${["CONTAMINATION","PIPE_BURST","SILENT_LEAK","LOW_PRESSURE","ILLEGAL_TAP","VALVE_FAULT","METER_ISSUE"].map((c) =>
              `<option value="${c}" ${state.complaintCat === c ? "selected" : ""}>${c}</option>`
            ).join("")}
          </select>
          <label class="checkbox-row" style="margin:0"><input type="checkbox" id="contam-toggle" ${state.contamOnly ? "checked" : ""}/> Contamination only</label>
        </div>
      </div>
      ${renderTable(
        [
          { key: "date_key", label: "Date" },
          { key: "dma_id", label: "DMA", render: (v, r) => `<strong>${v}</strong> · ${esc(r.dma_name)}` },
          { key: "raw_text", label: "Raw Citizen Message", render: (v, r) => `<div style="max-width:300px"><div>${esc(v)}</div><small class="muted">${esc(r.ai_summary)}</small></div>` },
          { key: "ai_category", label: "AI Category", render: (v) => badge(v) },
          { key: "ai_severity", label: "Sev", num: true, render: (v) => `<strong>${v}/5</strong>` },
          { key: "contamination_flag", label: "Health", render: (v) => v ? badge("CONTAM RISK", "badge-red") : badge("Normal", "badge-slate") },
          { key: "ai_confidence", label: "Conf", num: true, render: (v) => `${Math.round(v * 100)}%` },
          { key: "extraction_source", label: "Source", render: (v) => badge(v, v === "deepseek-api" ? "badge-green" : "badge-slate") },
        ],
        data.rows,
        { rowClick: true, rowKey: "dma_id" }
      )}
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">Water Quality &amp; Sewage-Ingress Alerts</h3>
          <p class="card-sub">Lab samples cross-joined with daily SCADA minimum pressure</p>
        </div>
      </div>
      ${renderTable(
        [
          { key: "date_key", label: "Date" },
          { key: "dma_id", label: "DMA", render: (v, r) => `<strong>${v}</strong> · ${esc(r.dma_name)}` },
          { key: "sampling_point", label: "Sampling Point" },
          { key: "residual_chlorine_mg_l", label: "Chlorine mg/L", num: true },
          { key: "turbidity_ntu", label: "Turbidity NTU", num: true },
          { key: "min_pressure_bar", label: "Min P (bar)", num: true },
          { key: "coliform_detected", label: "Coliform", render: (v) => v ? badge("DETECTED", "badge-red") : badge("Clear", "badge-green") },
          { key: "ingress_risk_level", label: "Ingress Risk", render: (v) => badge(v) },
        ],
        data.water_quality_alerts
      )}
    </div>
  `;

  JalCharts.hBar(
    document.getElementById("ch-comp-cat"),
    data.by_category.map((x) => ({
      label: x.ai_category.replaceAll("_", " "),
      value: x.cnt,
      color: x.ai_category === "CONTAMINATION" ? "#D94848" : x.ai_category === "PIPE_BURST" ? "#C2410C" : "#0B6E75",
    }))
  );
  JalCharts.multiLine(
    document.getElementById("ch-ingress"),
    data.dma11_ingress_curve.map((x) => x.date_key),
    [
      { label: "Min Pressure (bar)", values: data.dma11_ingress_curve.map((x) => x.avg_min_pressure), color: "#2F6FA5", area: true },
      { label: "Residual Chlorine (mg/L)", values: data.dma11_ingress_curve.map((x) => x.avg_chlorine), color: "#D94848" },
    ],
    { zeroMin: true }
  );

  root.querySelectorAll("[data-sample]").forEach((btn) => {
    btn.addEventListener("click", () => { document.getElementById("comp-text").value = samples[Number(btn.dataset.sample)]; });
  });
  document.getElementById("cat-filter").addEventListener("change", (e) => { state.complaintCat = e.target.value; renderComplaints(root); });
  document.getElementById("contam-toggle").addEventListener("change", (e) => { state.contamOnly = e.target.checked; renderComplaints(root); });
  root.querySelectorAll("tbody tr.clickable").forEach((tr) => tr.addEventListener("click", () => openDmaDrawer(tr.dataset.key)));

  document.getElementById("complaint-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("comp-submit");
    btn.disabled = true;
    btn.textContent = "Parsing…";
    try {
      const res = await api("/api/complaints", {
        method: "POST",
        body: JSON.stringify({
          raw_text: document.getElementById("comp-text").value,
          channel: document.getElementById("comp-channel").value,
          landmark: document.getElementById("comp-landmark").value || null,
        }),
      });
      document.getElementById("comp-result").innerHTML = `
        <div class="brief-box">
          <h4>Saved Complaint #${res.complaint_id} → ${res.dma_id} (${esc(res.dma_name)})</h4>
          <div class="badge-row">
            ${badge(res.ai_category)}
            ${badge("Severity " + res.ai_severity + "/5", res.ai_severity >= 4 ? "badge-red" : "badge-amber")}
            ${res.contamination_flag ? badge("CONTAMINATION FLAG", "badge-red") : ""}
            ${badge(Math.round(res.ai_confidence * 100) + "% conf", "badge-teal")}
            ${badge(res.extraction_source, "badge-slate")}
          </div>
          <p style="margin:4px 0;font-size:12.6px"><strong>Summary:</strong> ${esc(res.ai_summary)}<br><strong>Recommended Action:</strong> ${esc(res.ai_recommended_action)}</p>
        </div>
      `;
      toast(`Complaint #${res.complaint_id} parsed & inserted into SQLite!`);
      document.getElementById("comp-text").value = "";
      setTimeout(() => renderComplaints(root), 1800);
    } catch (err) {
      document.getElementById("comp-result").innerHTML = `<div class="error-banner">${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "✦ Parse with AI & Save to SQL";
    }
  });
}

/* --------------------------------------------------------------------------
 * Page 4: Repair ROI & Phantom-Fix Audit + Budget What-If Simulator
 * -------------------------------------------------------------------------- */
async function renderRepairs(root) {
  const [repData, simData] = await Promise.all([
    api("/api/repairs"),
    api("/api/simulator", { method: "POST", body: JSON.stringify({ budget_lakhs: state.budgetLakhs, strategy: state.simStrategy }) }),
  ]);
  const s = repData.summary;
  const closedForChart = repData.rows.filter((r) => r.contractor_status === "CLOSED" && r.pre_7d_mnf_lph && r.post_7d_mnf_lph);

  root.innerHTML = `
    <div class="kpi-grid-4">
      <div class="kpi-card bad">
        <div class="kpi-label">Phantom / Failed Fixes</div>
        <div class="kpi-value">${s.failed_fixes}</div>
        <div class="kpi-foot">${fmtINR(s.wasted_inr)} billed without cutting night flow</div>
      </div>
      <div class="kpi-card good">
        <div class="kpi-label">Verified Effective Fixes</div>
        <div class="kpi-value">${s.verified_fixes}</div>
        <div class="kpi-foot">${fmt(s.saved_kl_day, 1)} kL/day permanently recovered</div>
      </div>
      <div class="kpi-card warn">
        <div class="kpi-label">Partial Fixes Found</div>
        <div class="kpi-value">${s.partial_fixes}</div>
        <div class="kpi-foot">Clamp reduced flow 5–22%; secondary leak open</div>
      </div>
      <div class="kpi-card blue">
        <div class="kpi-label">Total Pending Capex Needed</div>
        <div class="kpi-value">₹${fmt(simData.total_actionable_cost_lakhs, 2)} L</div>
        <div class="kpi-foot">Across all active anomaly zones</div>
      </div>
    </div>

    <div class="sim-banner">
      <div>
        <h3>What-If Repair Budget Optimizer (₹${fmt(state.budgetLakhs, 1)} Lakhs)</h3>
        <p id="sim-headline">${esc(simData.jalnetra_advantage.headline)}</p>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button class="pill ${state.simStrategy === "roi" ? "active" : ""}" style="${state.simStrategy === "roi" ? "background:#2DD4BF;color:#0C1F2B;border-color:#2DD4BF" : "color:#fff;background:transparent;border-color:rgba(255,255,255,0.4)"}" data-strat="roi">ROI + Health</button>
        <button class="pill ${state.simStrategy === "priority" ? "active" : ""}" style="${state.simStrategy === "priority" ? "background:#2DD4BF;color:#0C1F2B;border-color:#2DD4BF" : "color:#fff;background:transparent;border-color:rgba(255,255,255,0.4)"}" data-strat="priority">Priority Score</button>
      </div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-bottom:8px">
        <strong style="min-width:170px">Repair Budget: <span id="budget-val" style="color:var(--teal)">₹${fmt(state.budgetLakhs, 1)} L</span></strong>
        <input type="range" id="budget-slider" min="1" max="12" step="0.5" value="${state.budgetLakhs}" style="flex:1;min-width:200px" />
        <span class="muted">Optimal pack payback: <strong>${simData.recommended.payback_days ?? "—"} days</strong></span>
      </div>
      <div class="compare-box">
        <div class="compare-card winner">
          <span class="badge badge-teal">JALNETRA ${state.simStrategy.toUpperCase()} ALLOCATION</span>
          <strong>${fmt(simData.recommended.recoverable_kl_day, 1)} kL/day recovered</strong>
          <div class="muted">Annual savings: <b>₹${fmt(simData.recommended.annual_prod_saving_lakhs, 2)} L/yr</b> · CO₂ avoided: <b>${fmt(simData.recommended.annual_co2_avoided_tonnes, 1)} t/yr</b> · Budget used: ₹${fmt(simData.recommended.budget_used_lakhs, 2)}L</div>
        </div>
        <div class="compare-card">
          <span class="badge badge-slate">NAIVE: LOUDEST COMPLAINT FIRST</span>
          <strong>${fmt(simData.naive_complaints_first.recoverable_kl_day, 1)} kL/day recovered</strong>
          <div class="muted">Annual savings: <b>₹${fmt(simData.naive_complaints_first.annual_prod_saving_lakhs, 2)} L/yr</b> · Budget used: ₹${fmt(simData.naive_complaints_first.budget_used_lakhs, 2)}L</div>
        </div>
      </div>
      <div style="margin-top:12px">
        ${renderTable(
          [
            { key: "dma_id", label: "DMA", render: (v, r) => `<strong>${v}</strong> · ${esc(r.dma_name)}` },
            { key: "anomaly_type", label: "Type", render: (v) => badge(v) },
            { key: "action_label", label: "Recommended Intervention" },
            { key: "cost_inr", label: "Cost", num: true, render: (v) => fmtINR(v) },
            { key: "recoverable_kl_day", label: "Save kL/d", num: true, render: (v) => `<strong>${fmt(v, 1)}</strong>` },
            { key: "annual_saving_lakhs", label: "₹L/yr Saved", num: true, render: (v) => `₹${fmt(v, 2)}L` },
            { key: "payback_days", label: "Payback", num: true, render: (v) => `${v}d` },
          ],
          simData.recommended.selected_dmas,
          { rowClick: true, rowKey: "dma_id" }
        )}
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Pre vs Post 7-Day MNF Audit (Exposes Phantom Fixes!)</h3>
            <p class="card-sub">Flat red/teal bars on WO-1014 & WO-1018 prove leak was NOT fixed despite CLOSED status</p>
          </div>
        </div>
        <div class="chart-box" id="ch-prepost"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Contractor Accountability Scorecard</h3>
            <p class="card-sub">Measured by real verified liters saved per ₹1 billed — not ticket closure count</p>
          </div>
        </div>
        ${renderTable(
          [
            { key: "contractor_name", label: "Contractor", render: (v) => `<strong>${esc(v)}</strong>` },
            { key: "total_closed", label: "Closed", num: true },
            { key: "verified_fixes", label: "Verified", num: true },
            { key: "failed_fixes", label: "Failed", num: true, render: (v) => v > 0 ? `<strong style="color:var(--red)">${v}</strong>` : "0" },
            { key: "billed_lakhs", label: "Billed ₹L", num: true, render: (v) => fmt(v, 2) },
            { key: "saved_kl_day", label: "Saved kL/d", num: true, render: (v) => fmt(v, 1) },
            { key: "liters_per_inr", label: "L / ₹1", num: true, render: (v) => `<strong>${fmt(v, 3)}</strong>` },
          ],
          repData.scorecard
        )}
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">All Repair Work Orders &amp; SQL Audit Verdicts</h3>
          <p class="card-sub">Preventive valve/meter jobs on healthy DMAs are separated cleanly as PREVENTIVE OK (zero false positives)</p>
        </div>
      </div>
      ${renderTable(
        [
          { key: "work_order_id", label: "WO #", render: (v) => `<strong>${v}</strong>` },
          { key: "dma_id", label: "DMA", render: (v, r) => `${v} · ${esc(r.dma_name)}` },
          { key: "contractor_name", label: "Contractor" },
          { key: "repair_method", label: "Method" },
          { key: "repair_cost_inr", label: "Cost", num: true, render: (v) => fmtINR(v) },
          { key: "pre_7d_mnf_lph", label: "Pre 7d LPH", num: true, render: (v) => fmt(v, 0) },
          { key: "post_7d_mnf_lph", label: "Post 7d LPH", num: true, render: (v) => fmt(v, 0) },
          { key: "mnf_reduction_pct", label: "MNF Drop", num: true, render: (v) => `${fmt(v, 1)}%` },
          { key: "audit_verdict", label: "Audit Verdict", render: (v) => badge(v) },
        ],
        repData.rows,
        { rowClick: true, rowKey: "dma_id" }
      )}
    </div>
  `;

  JalCharts.barChart(
    document.getElementById("ch-prepost"),
    closedForChart.map((r) => r.work_order_id),
    [
      { label: "Pre-Repair 7d MNF (LPH)", values: closedForChart.map((r) => r.pre_7d_mnf_lph), color: "#94A3B8" },
      { label: "Post-Repair 7d MNF (LPH)", values: closedForChart.map((r) => r.post_7d_mnf_lph), color: "#0B6E75", colors: closedForChart.map((r) => r.audit_verdict === "PHANTOM_OR_FAILED_FIX" ? "#D94848" : r.audit_verdict === "VERIFIED_EFFECTIVE" ? "#15996D" : "#0B6E75") },
    ],
    { unit: "LPH" }
  );

  let sliderTimer;
  document.getElementById("budget-slider").addEventListener("input", (e) => {
    state.budgetLakhs = Number(e.target.value);
    document.getElementById("budget-val").textContent = `₹${state.budgetLakhs.toFixed(1)} L`;
    clearTimeout(sliderTimer);
    sliderTimer = setTimeout(() => renderRepairs(root), 180);
  });
  root.querySelectorAll("[data-strat]").forEach((b) => b.addEventListener("click", () => { state.simStrategy = b.dataset.strat; renderRepairs(root); }));
  root.querySelectorAll("tbody tr.clickable").forEach((tr) => tr.addEventListener("click", () => openDmaDrawer(tr.dataset.key)));
}

/* --------------------------------------------------------------------------
 * Page 5: Live Read-Only SQL Lab
 * -------------------------------------------------------------------------- */
async function renderSqlLab(root) {
  if (!state.showcaseQueries.length) {
    const res = await api("/api/sql-showcase");
    state.showcaseQueries = res.queries;
    state.activeSql = state.showcaseQueries[0]?.sql || "";
  }

  root.innerHTML = `
    <div class="grid-12" style="grid-template-columns: 310px 1fr">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">10 Showcase Queries</h3>
            <p class="card-sub">CTEs, Window Functions, Pareto & Audits</p>
          </div>
        </div>
        <div class="query-chip-list">
          ${state.showcaseQueries.map((q) => `
            <button class="query-chip" data-qid="${q.id}">
              <strong>${q.id}: ${esc(q.title)}</strong>
              <small>${esc(q.badge)}</small>
            </button>
          `).join("")}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Interactive Read-Only SQL Editor</h3>
            <p class="card-sub">Protected by SQLite <code>mode=ro</code> URI + DML/DDL keyword guard (only SELECT/WITH allowed)</p>
          </div>
          <div style="display:flex;gap:8px">
            <button class="btn btn-secondary btn-sm" id="sql-export-csv">↓ Export CSV</button>
            <button class="btn btn-primary btn-sm" id="sql-run-btn">▶ Run SQL (Ctrl+Enter)</button>
          </div>
        </div>
        <textarea class="sql-editor" id="sql-input" spellcheck="false">${esc(state.activeSql)}</textarea>
        <div id="sql-meta-bar" class="muted" style="margin:8px 0"></div>
        <div id="sql-output"></div>
      </div>
    </div>
  `;

  async function runQuery() {
    const sql = document.getElementById("sql-input").value;
    state.activeSql = sql;
    const out = document.getElementById("sql-output");
    const meta = document.getElementById("sql-meta-bar");
    meta.textContent = "Executing against jalnetra.db (read-only)…";
    try {
      const r = await api("/api/sql-lab", { method: "POST", body: JSON.stringify({ sql }) });
      meta.innerHTML = `✓ Returned <strong>${r.row_count}</strong> row(s) in <strong>${r.execution_ms} ms</strong>${r.truncated ? " (truncated to 250)" : ""}`;
      out.innerHTML = renderTable(r.columns.map((c) => ({ key: c, label: c, num: r.rows.length && typeof r.rows[0][c] === "number" })), r.rows);
    } catch (err) {
      meta.textContent = "";
      out.innerHTML = `<div class="error-banner"><strong>Query Blocked / Error:</strong> ${esc(err.message)}</div>`;
    }
  }

  document.getElementById("sql-run-btn").addEventListener("click", runQuery);
  document.getElementById("sql-input").addEventListener("keydown", (e) => { if (e.ctrlKey && e.key === "Enter") runQuery(); });
  root.querySelectorAll("[data-qid]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const q = state.showcaseQueries.find((x) => x.id === btn.dataset.qid);
      if (q) {
        document.getElementById("sql-input").value = q.sql;
        runQuery();
      }
    });
  });
  document.getElementById("sql-export-csv").addEventListener("click", async () => {
    const sql = document.getElementById("sql-input").value;
    const res = await fetch("/api/export/query-csv", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sql }),
    });
    if (!res.ok) return toast("Fix SQL error before exporting CSV.");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "jalnetra_query_result.csv"; a.click();
    URL.revokeObjectURL(url);
    toast("Downloaded jalnetra_query_result.csv");
  });

  runQuery();
}

/* --------------------------------------------------------------------------
 * Page 6: DeepSeek AI Copilot & Power BI Download Hub
 * -------------------------------------------------------------------------- */
async function renderCopilot(root) {
  const assets = await api("/api/powerbi/assets");
  const prompts = [
    "Kaunse zones mein sabse zyada paisa leak ho raha hai?",
    "Which contractor repairs failed to cut night flow?",
    "Illegal night water theft kahan ho raha hai?",
    "How many days earlier did SQL catch leaks before citizen complaints?",
    "Show sewage ingress & chlorine contamination alerts",
    "Pipe material vs 3-year burst history",
  ];

  root.innerHTML = `
    <div class="card" style="margin-bottom:16px;border-top:3px solid var(--teal)">
      <div class="card-header">
        <div>
          <h3 class="card-title">DeepSeek NL-to-SQL Analytics Copilot (English &amp; Hinglish)</h3>
          <p class="card-sub">Ask any municipal water question → generates verified read-only SQL → executes live → returns insight + chart + table</p>
        </div>
        <button class="btn btn-secondary btn-sm" id="copilot-settings-btn">⚙ Configure DeepSeek Key</button>
      </div>
      <div class="chip-row">
        ${prompts.map((p) => `<button class="chip-btn" data-cp="${esc(p)}">${esc(p)}</button>`).join("")}
      </div>
      <form id="copilot-form" style="display:flex;gap:8px;flex-wrap:wrap">
        <input type="text" id="copilot-q" style="flex:1;min-width:260px" placeholder="Ask in English or Hinglish — e.g. 'Kaunse zones mein CO2 aur bijli waste ho rahi hai?'" required />
        <button type="submit" class="btn btn-primary" id="copilot-btn">✦ Ask Copilot</button>
      </form>
      <div id="copilot-result"></div>
    </div>

    <div class="grid-3">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Power BI Kit Files</h3>
            <p class="card-sub">Import into Power BI Desktop</p>
          </div>
        </div>
        <div class="asset-list">
          ${assets.kit_files.map((f) => `
            <div class="asset-item">
              <div><strong>${esc(f.name)}</strong><small>${esc(f.label)} · ${f.size_kb} KB</small></div>
              <a class="btn btn-secondary btn-sm" href="${f.url}" download>↓</a>
            </div>
          `).join("")}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">SQL Scripts (3 Dialects)</h3>
            <p class="card-sub">SQLite, PostgreSQL &amp; T-SQL</p>
          </div>
        </div>
        <div class="asset-list">
          ${assets.sql_files.map((f) => `
            <div class="asset-item">
              <div><strong>${esc(f.name)}</strong><small>${f.size_kb} KB</small></div>
              <a class="btn btn-secondary btn-sm" href="${f.url}" download>↓</a>
            </div>
          `).join("")}
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Star-Schema CSV Exports</h3>
            <p class="card-sub">10 verified tables in powerbi/data/</p>
          </div>
        </div>
        <div class="asset-list" style="max-height:280px;overflow-y:auto">
          ${assets.csv_files.map((f) => `
            <div class="asset-item">
              <div><strong>${esc(f.name)}</strong><small>${f.size_kb} KB</small></div>
              <a class="btn btn-secondary btn-sm" href="${f.url}" download>↓</a>
            </div>
          `).join("")}
        </div>
      </div>
    </div>
  `;

  document.getElementById("copilot-settings-btn").addEventListener("click", openSettings);
  root.querySelectorAll("[data-cp]").forEach((b) => {
    b.addEventListener("click", () => {
      document.getElementById("copilot-q").value = b.dataset.cp;
      document.getElementById("copilot-form").dispatchEvent(new Event("submit", { cancelable: true }));
    });
  });

  document.getElementById("copilot-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = document.getElementById("copilot-q").value.trim();
    if (!q) return;
    const btn = document.getElementById("copilot-btn");
    const out = document.getElementById("copilot-result");
    btn.disabled = true; btn.textContent = "Thinking…";
    out.innerHTML = `<div class="muted" style="padding:14px">Translating question to verified read-only SQL…</div>`;
    try {
      const res = await api("/api/copilot", { method: "POST", body: JSON.stringify({ question: q }) });
      const metricPriority = ["daily_rev_loss_inr", "monthly_rev_loss_lakhs", "rev_loss_lakhs", "est_daily_leak_kl", "nrw_pct", "early_warning_lead_days", "annual_co2_tonnes", "total_bursts_3yr", "apparent_loss_lakhs", "mnf_reduction_pct", "verified_saved_kl_per_day", "complaints"];
      const firstNumCol =
        metricPriority.find((k) => res.columns.includes(k) && res.rows.length && typeof res.rows[0][k] === "number") ||
        [...res.columns].reverse().find((c) => res.rows.length && typeof res.rows[0][c] === "number" && !c.includes("rank") && !c.includes("hour"));
      const labelCol = res.columns.find((c) => c.includes("name") || c.includes("zone") || c.includes("material") || c.includes("order") || c.includes("id")) || res.columns[0];
      const chartRows = firstNumCol ? [...res.rows].sort((a, b) => Number(b[firstNumCol] || 0) - Number(a[firstNumCol] || 0)).slice(0, 8) : [];

      out.innerHTML = `
        <div class="copilot-msg">
          <div class="badge-row">
            ${badge("ENGINE: " + res.engine_used, res.engine_used === "deepseek-api" ? "badge-green" : "badge-amber")}
            ${badge(res.row_count + " rows · " + res.execution_ms + " ms", "badge-teal")}
          </div>
          ${res.fallback_note ? `<div class="muted" style="margin-bottom:4px">ℹ ${esc(res.fallback_note)}</div>` : ""}
          <div class="copilot-insight">${esc(res.insight)}</div>
          <div class="sql-code-preview">${esc(res.sql)}</div>
          ${firstNumCol && res.rows.length > 1 && res.rows.length <= 12 ? `<div class="muted" style="margin-top:8px;font-weight:600">Chart metric: <code>${esc(firstNumCol)}</code> (sorted descending)</div><div class="chart-box" id="ch-copilot" style="margin:6px 0 10px"></div>` : ""}
          ${renderTable(res.columns.map((c) => ({ key: c, label: c, num: res.rows.length && typeof res.rows[0][c] === "number" })), res.rows)}
        </div>
      `;
      if (firstNumCol && document.getElementById("ch-copilot")) {
        JalCharts.hBar(
          document.getElementById("ch-copilot"),
          chartRows.map((r) => ({ label: String(r[labelCol] ?? ""), value: Number(r[firstNumCol] || 0), color: "#0B6E75" }))
        );
      }
    } catch (err) {
      out.innerHTML = `<div class="error-banner">${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false; btn.textContent = "✦ Ask Copilot";
    }
  });
}

/* --------------------------------------------------------------------------
 * Slide-Over DMA Deep-Dive & DeepSeek Engineering Brief
 * -------------------------------------------------------------------------- */
async function openDmaDrawer(dmaId, autoBrief = false) {
  const backdrop = document.getElementById("drawer-backdrop");
  const drawer = document.getElementById("dma-drawer");
  const body = document.getElementById("drawer-body");
  backdrop.classList.remove("hidden");
  drawer.classList.remove("hidden");
  document.getElementById("drawer-title").textContent = `${dmaId} — Loading…`;
  document.getElementById("drawer-badges").innerHTML = "";
  body.innerHTML = `<div class="loading-state">Loading 90-day SCADA telemetry & pipe registry…</div>`;

  try {
    const d = await api(`/api/dmas/${dmaId}/detail`);
    const z = d.dma;
    document.getElementById("drawer-title").textContent = `${z.dma_id} · ${z.dma_name}`;
    document.getElementById("drawer-subtitle").textContent = `${z.city_zone} Zone · ${z.primary_pipe_material} Pipes (${z.avg_pipe_age_yrs} yrs) · Pop ${Number(z.population_served).toLocaleString("en-IN")} · Engineer: ${z.ward_engineer}`;
    document.getElementById("drawer-badges").innerHTML = `${badge(z.anomaly_type)} ${badge(z.repair_urgency_tier)} ${badge("Score " + z.priority_score, "badge-teal")}`;

    body.innerHTML = `
      <div class="grid-3" style="margin-bottom:12px">
        <div class="compare-card"><span class="muted">Est. Leak</span><strong>${fmt(z.est_daily_leak_kl, 1)} kL/d</strong></div>
        <div class="compare-card"><span class="muted">Rev Loss/day</span><strong>${fmtINR(z.est_daily_rev_loss_inr)}</strong></div>
        <div class="compare-card"><span class="muted">Est. Payback</span><strong>${z.est_payback_days > 999 ? "—" : z.est_payback_days + "d"}</strong></div>
      </div>

      <button class="btn btn-primary" id="gen-brief-btn" style="width:100%;justify-content:center;margin-bottom:12px">
        ✦ Generate ${state.aiConfig?.is_deepseek_live ? "DeepSeek" : "AI"} Engineering Root-Cause Brief
      </button>
      <div id="drawer-brief-area"></div>

      <div class="card" style="margin-bottom:12px">
        <h4 class="card-title" style="margin-bottom:8px">90-Day Night Flow (MNF) vs Baseline</h4>
        <div class="chart-box" id="dr-ch-mnf"></div>
      </div>
      <div class="card" style="margin-bottom:12px">
        <h4 class="card-title" style="margin-bottom:8px">24-Hour Inflow vs Est. Legitimate Demand</h4>
        <div class="chart-box" id="dr-ch-hr"></div>
      </div>
      <div class="card" style="margin-bottom:12px">
        <h4 class="card-title" style="margin-bottom:8px">Pipe Segments (Lowest Condition First)</h4>
        ${renderTable(
          [
            { key: "pipe_id", label: "Pipe" },
            { key: "street_landmark", label: "Landmark" },
            { key: "material", label: "Mat" },
            { key: "install_year", label: "Yr", num: true },
            { key: "historical_bursts_3yr", label: "Bursts", num: true },
            { key: "condition_score", label: "Cond", num: true, render: (v) => `<strong>${v}</strong>/100` },
          ],
          d.pipes
        )}
      </div>
      <div class="card">
        <h4 class="card-title" style="margin-bottom:8px">Recent Citizen Complaints (${d.recent_complaints.length})</h4>
        ${d.recent_complaints.length ? d.recent_complaints.map((c) => `
          <div style="border-bottom:1px solid var(--border);padding:8px 0">
            <div class="badge-row">${badge(c.ai_category)} ${badge("Sev " + c.ai_severity + "/5", c.ai_severity >= 4 ? "badge-red" : "badge-slate")} <span class="muted">${c.date_key} · ${c.channel}</span></div>
            <div style="font-size:12.4px">${esc(c.raw_text)}</div>
          </div>
        `).join("") : `<div class="muted">No recent citizen complaints in this zone.</div>`}
      </div>
    `;

    JalCharts.multiLine(
      document.getElementById("dr-ch-mnf"),
      d.daily_series.map((x) => x.date_key),
      [
        { label: "Actual MNF (LPH)", values: d.daily_series.map((x) => x.mnf_lph), color: "#D94848", area: true },
        { label: "Baseline (LPH)", values: d.daily_series.map((x) => x.baseline_mnf_lph), color: "#0B6E75", dashed: true },
      ],
      { height: 200 }
    );
    JalCharts.multiLine(
      document.getElementById("dr-ch-hr"),
      d.hourly_profile.map((x) => `${String(x.hour_of_day).padStart(2, "0")}:00`),
      [
        { label: "Actual Inflow", values: d.hourly_profile.map((x) => x.inflow_lph), color: "#D98218" },
        { label: "Est. Demand", values: d.hourly_profile.map((x) => x.est_cons_lph), color: "#15996D", dashed: true },
      ],
      { height: 190, zeroMin: true }
    );

    const runBrief = async () => {
      const area = document.getElementById("drawer-brief-area");
      const btn = document.getElementById("gen-brief-btn");
      btn.disabled = true; btn.textContent = "Generating engineering brief…";
      try {
        const b = await api(`/api/brief/${dmaId}`, { method: "POST" });
        area.innerHTML = `
          <div class="brief-box">
            <div class="badge-row">${badge("ENGINE: " + b.engine_used, b.engine_used === "deepseek-api" ? "badge-green" : "badge-amber")} ${badge("Confidence: " + b.confidence_label, "badge-teal")}</div>
            <h4>${esc(b.headline)}</h4>
            <p style="margin:4px 0 8px;font-size:12.6px">${esc(b.root_cause_hypothesis)}</p>
            <p style="margin:4px 0;font-size:12.5px"><strong>Recommended Action:</strong> ${esc(b.recommended_action)}</p>
            <ul>${(b.field_checklist || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
            <p style="margin:6px 0 2px;font-size:12px"><strong>Health Advisory:</strong> ${esc(b.health_advisory)}</p>
            <p style="margin:2px 0 0;font-size:12px;color:#9A3412"><strong>Avoid This Mistake:</strong> ${esc(b.avoid_mistake)}</p>
          </div>
        `;
      } catch (err) {
        area.innerHTML = `<div class="error-banner">${esc(err.message)}</div>`;
      } finally {
        btn.disabled = false;
        btn.textContent = `✦ Regenerate Root-Cause Brief`;
      }
    };
    document.getElementById("gen-brief-btn").addEventListener("click", runBrief);
    if (autoBrief) runBrief();
  } catch (err) {
    body.innerHTML = `<div class="error-banner">${esc(err.message)}</div>`;
  }
}

function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.add("hidden");
  document.getElementById("dma-drawer").classList.add("hidden");
}

/* --------------------------------------------------------------------------
 * DeepSeek Settings Modal
 * -------------------------------------------------------------------------- */
function openSettings() {
  updateAiPill();
  document.getElementById("ds-model").value = state.aiConfig?.deepseek_model || "deepseek-chat";
  document.getElementById("ds-base-url").value = state.aiConfig?.deepseek_base_url || "https://api.deepseek.com";
  document.getElementById("settings-backdrop").classList.remove("hidden");
}

function closeSettings() {
  document.getElementById("settings-backdrop").classList.add("hidden");
}

/* Wire Events */
document.querySelectorAll("#main-nav .nav-item").forEach((btn) => btn.addEventListener("click", () => navigate(btn.dataset.page)));
document.querySelectorAll("#zone-slicer-bar .pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.zone = btn.dataset.zone;
    document.querySelectorAll("#zone-slicer-bar .pill").forEach((p) => p.classList.toggle("active", p.dataset.zone === state.zone));
    renderOverview(document.getElementById("view-root"));
  });
});
document.getElementById("close-drawer").addEventListener("click", closeDrawer);
document.getElementById("drawer-backdrop").addEventListener("click", closeDrawer);
document.getElementById("open-ai-settings").addEventListener("click", openSettings);
document.getElementById("close-settings").addEventListener("click", closeSettings);
document.getElementById("ds-save-btn").addEventListener("click", async () => {
  const res = await api("/api/config/ai", {
    method: "POST",
    body: JSON.stringify({
      api_key: document.getElementById("ds-api-key").value,
      model: document.getElementById("ds-model").value,
      base_url: document.getElementById("ds-base-url").value,
      persist: document.getElementById("ds-persist").checked,
    }),
  });
  state.aiConfig = res;
  updateAiPill();
  closeSettings();
  toast(res.is_deepseek_live ? "DeepSeek Live API enabled!" : "Switched to Local NLP Engine mode.");
});
document.getElementById("ds-clear-btn").addEventListener("click", async () => {
  const res = await api("/api/config/ai", {
    method: "POST",
    body: JSON.stringify({ api_key: "", persist: document.getElementById("ds-persist").checked }),
  });
  state.aiConfig = res;
  document.getElementById("ds-api-key").value = "";
  updateAiPill();
  closeSettings();
  toast("Running in offline Local NLP Engine mode.");
});

// Resize listener for crisp SVG reflow
let resizeT;
window.addEventListener("resize", () => {
  clearTimeout(resizeT);
  resizeT = setTimeout(() => { if (state.page !== "sqllab") renderCurrentPage(); }, 220);
});

// Boot
(async function boot() {
  await loadHealth();
  await renderCurrentPage();
})();
