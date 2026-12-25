/* AGRI VISION — Client-side dashboard (works on GitHub Pages & dashboard/server.py) */

const I18N = {
  en: {
    appTitle: "AGRI VISION",
    appSubtitle: "Smart Rover Crop Monitoring & Variable-Rate Spraying",
    cropRow: "Crop Row",
    infectionLevel: "Infection Level",
    applyFilters: "Apply Filters",
    reset: "Reset",
    severityByRow: "Infection Severity by Monitoring Stop",
    rowOverview: "Crop Row Overview",
    alertCenter: "Alert Center",
    downloadPdf: "Print / Save PDF",
    exportCsv: "Export CSV",
    telemetryLog: "Row-Wise Telemetry Log",
    navDashboard: "Dashboard",
    navMonitoring: "Monitoring",
    navAlerts: "Alerts",
    navReports: "Reports",
  },
  kn: {
    appTitle: "ಅಗ್ರಿ ವಿಷನ್",
    appSubtitle: "ಸ್ಮಾರ್ಟ್ ರೋವರ್ ಬೆಳೆ ಆರೋಗ್ಯ ಮೇಲ್ವಿಚಾರಣೆ ಮತ್ತು ಸಿಂಪಡಣೆ",
    cropRow: "ಬೆಳೆ ಸಾಲು",
    infectionLevel: "ಸೋಂಕು ಮಟ್ಟ",
    applyFilters: "ಫಿಲ್ಟರ್ ಅನ್ವಯಿಸಿ",
    reset: "ಮರುಹೊಂದಿಸಿ",
    severityByRow: "ಪ್ರತಿ ನಿಲ್ದಾಣದ ಸೋಂಕಿನ ತೀವ್ರತೆ",
    rowOverview: "ಬೆಳೆ ಸಾಲಿನ ಅವಲೋಕನ",
    alertCenter: "ಎಚ್ಚರಿಕೆ ಕೇಂದ್ರ",
    downloadPdf: "PDF ಮುದ್ರಣ / ಉಳಿಸಿ",
    exportCsv: "CSV ರಫ್ತು",
    telemetryLog: "ಸಾಲುವಾರು ಟೆಲಿಮೆಟ್ರಿ ದಾಖಲೆ",
    navDashboard: "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್",
    navMonitoring: "ಮೇಲ್ವಿಚಾರಣೆ",
    navAlerts: "ಎಚ್ಚರಿಕೆಗಳು",
    navReports: "ವರದಿಗಳು",
  },
};

let allRecords = [];
let filteredRecords = [];
let resolvedKeys = new Set(JSON.parse(localStorage.getItem("agriVisionResolved") || "[]"));
let currentAlertFilter = "all";
let currentLang = "en";

function classifySeverity(pct) {
  if (pct >= 75) return "critical";
  if (pct >= 50) return "high";
  if (pct >= 15) return "moderate";
  return "low";
}

function severityLabel(level) {
  return { critical: "Critical", high: "High Risk", moderate: "Moderate", low: "Low Risk" }[level] || level;
}

function barColor(level) {
  return { critical: "#dc2626", high: "#ea580c", moderate: "#ca8a04", low: "#16a34a" }[level];
}

function alertKey(rec) {
  return `${rec.timestamp}|${rec.crop_row_id}|${rec.plant_stop_id}`;
}

async function loadData() {
  const badge = document.getElementById("dataBadge");
  try {
    const apiRes = await fetch("/api/telemetry");
    if (apiRes.ok) {
      const payload = await apiRes.json();
      allRecords = payload.records || [];
      badge.textContent = payload.source === "live" ? "LIVE ROVER" : "DEMO DATA";
      badge.className = `badge ${payload.source === "live" ? "badge-live" : "badge-demo"}`;
      return;
    }
  } catch (_) {
    // Expected when opened statically (e.g. GitHub Pages)
  }
  const res = await fetch("sample_data.json");
  allRecords = await res.json();
  badge.textContent = "DEMO DATA";
  badge.className = "badge badge-demo";
}

function populateRowFilter() {
  const select = document.getElementById("filterRow");
  const prev = select.value;
  const rows = [...new Set(allRecords.map((r) => r.crop_row_id))];
  select.innerHTML = `<option value="all">All</option>` + rows.map((r) => `<option value="${r}">${r}</option>`).join("");
  if (rows.includes(prev)) select.value = prev;
}

function applyFilters() {
  const rowVal = document.getElementById("filterRow").value;
  const lvlVal = document.getElementById("filterLevel").value;
  filteredRecords = allRecords.filter((rec) => {
    const matchRow = rowVal === "all" || rec.crop_row_id === rowVal;
    const matchLvl = lvlVal === "all" || classifySeverity(rec.infection_severity_pct) === lvlVal;
    return matchRow && matchLvl;
  });
  renderAll();
}

function avg(arr) {
  return arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0;
}

function renderKPIs() {
  const rows = new Set(filteredRecords.map((r) => r.crop_row_id)).size;
  const points = filteredRecords.length;
  const avgInf = avg(filteredRecords.map((r) => r.infection_severity_pct));
  const highRisk = filteredRecords.filter((r) => r.infection_severity_pct >= 50).length;
  const avgSoil = avg(filteredRecords.map((r) => r.soil_moisture_pct));
  const ripeCount = filteredRecords.filter((r) => r.riped_detected).length;

  const cards = [
    { val: rows, lbl: "Total Crop Rows", sub: "Row-wise coverage" },
    { val: points, lbl: "Monitoring Points", sub: "Plant stops logged" },
    { val: `${avgInf.toFixed(1)}%`, lbl: "Average Infection", sub: "Leaf severity ratio" },
    { val: highRisk, lbl: "High-Risk Plants", sub: "Severity ≥ 50%" },
    { val: `${avgSoil.toFixed(1)}%`, lbl: "Avg Soil Moisture", sub: "Field average" },
    { val: ripeCount, lbl: "Ripe Fruit Stops", sub: "Harvest ready" },
  ];

  document.getElementById("kpiGrid").innerHTML = cards
    .map(
      (c) => `
      <div class="kpi">
        <div class="kpi-val">${c.val}</div>
        <div class="kpi-lbl">${c.lbl}</div>
        <div class="kpi-sub">${c.sub}</div>
      </div>`
    )
    .join("");
}

function renderBars() {
  const container = document.getElementById("severityBars");
  if (!filteredRecords.length) {
    container.innerHTML = `<p class="subtitle">No telemetry records match the active filter.</p>`;
    return;
  }
  container.innerHTML = filteredRecords
    .map((r) => {
      const lvl = classifySeverity(r.infection_severity_pct);
      return `
      <div class="bar-row">
        <span>${r.crop_row_id} • ${r.plant_stop_id}</span>
        <div class="bar-track">
          <div class="bar-fill" style="width:${Math.min(100, r.infection_severity_pct)}%; background:${barColor(lvl)}"></div>
        </div>
        <strong>${r.infection_severity_pct}%</strong>
      </div>`;
    })
    .join("");
}

function renderRowCards() {
  const grouped = {};
  for (const rec of allRecords) {
    (grouped[rec.crop_row_id] ||= []).push(rec);
  }
  document.getElementById("rowCards").innerHTML = Object.entries(grouped)
    .map(([rowId, recs]) => {
      const avgInf = avg(recs.map((r) => r.infection_severity_pct));
      const lvl = classifySeverity(avgInf);
      return `
      <div class="card">
        <div class="row-card-head">
          <h3>${rowId}</h3>
          <span class="pill pill-${lvl}">${severityLabel(lvl)}</span>
        </div>
        <div class="metrics-2x2">
          <div><small>Average Infection</small><strong>${avgInf.toFixed(1)}%</strong></div>
          <div><small>Soil Moisture</small><strong>${avg(recs.map((r) => r.soil_moisture_pct)).toFixed(1)}%</strong></div>
          <div><small>Temperature</small><strong>${avg(recs.map((r) => r.temperature_c)).toFixed(1)} °C</strong></div>
          <div><small>Humidity</small><strong>${avg(recs.map((r) => r.humidity_pct)).toFixed(1)}%</strong></div>
        </div>
        <p class="subtitle" style="margin-top:10px;">Monitoring Points: ${recs.length}</p>
      </div>`;
    })
    .join("");
}

function renderAlerts() {
  const list = document.getElementById("alertList");
  const candidates = allRecords.filter((r) => r.infection_severity_pct >= 15);
  const shown = candidates.filter((r) => {
    const isResolved = resolvedKeys.has(alertKey(r));
    const lvl = classifySeverity(r.infection_severity_pct);
    if (currentAlertFilter === "resolved") return isResolved;
    if (currentAlertFilter === "all") return true;
    return !isResolved && lvl === currentAlertFilter;
  });

  if (!shown.length) {
    list.innerHTML = `<div class="card"><p class="subtitle">No alerts in this category.</p></div>`;
    return;
  }

  list.innerHTML = shown
    .sort((a, b) => b.infection_severity_pct - a.infection_severity_pct)
    .map((r) => {
      const key = alertKey(r);
      const isResolved = resolvedKeys.has(key);
      const lvl = classifySeverity(r.infection_severity_pct);
      return `
      <div class="card alert-card ${isResolved ? "resolved" : lvl}">
        <div class="row-card-head" style="margin-bottom:2px;">
          <div>
            <span class="pill pill-${isResolved ? "low" : lvl}">${isResolved ? "Resolved" : severityLabel(lvl)}</span>
            <strong style="margin-left:8px;">${r.crop_row_id} • ${r.plant_stop_id}</strong>
          </div>
          <span class="subtitle">${r.timestamp}</span>
        </div>
        <div>Infection Severity: <strong>${r.infection_severity_pct}%</strong> — ${r.action_taken}</div>
        <div class="alert-actions">
          <button class="btn btn-ghost" data-toggle-resolve="${encodeURIComponent(key)}">
            ${isResolved ? "Reopen Alert" : "Mark Resolved"}
          </button>
        </div>
      </div>`;
    })
    .join("");

  list.querySelectorAll("[data-toggle-resolve]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = decodeURIComponent(btn.dataset.toggleResolve);
      if (resolvedKeys.has(key)) resolvedKeys.delete(key);
      else resolvedKeys.add(key);
      localStorage.setItem("agriVisionResolved", JSON.stringify([...resolvedKeys]));
      renderAlerts();
    });
  });
}

function renderReports() {
  const avgInf = avg(filteredRecords.map((r) => r.infection_severity_pct));
  const healthScore = Math.max(0, Math.round(100 - avgInf * 0.65));
  const highRisk = filteredRecords.filter((r) => r.infection_severity_pct >= 50);
  const soilVals = filteredRecords.map((r) => r.soil_moisture_pct);
  const tempVals = filteredRecords.map((r) => r.temperature_c);
  const humVals = filteredRecords.map((r) => r.humidity_pct);

  document.getElementById("reportSummary").innerHTML = `
    <h2>AGRI VISION — Smart Crop Health Intelligence Report</h2>
    <div class="kpi-grid" style="margin-bottom:10px;">
      <div class="kpi"><div class="kpi-val">${healthScore}/100</div><div class="kpi-lbl">Overall Health Score</div></div>
      <div class="kpi"><div class="kpi-val">${avgInf.toFixed(1)}%</div><div class="kpi-lbl">Average Infection</div></div>
      <div class="kpi"><div class="kpi-val">${highRisk.length}</div><div class="kpi-lbl">High-Risk Stops</div></div>
    </div>
    <p class="subtitle">
      Soil Moisture: <strong>${avg(soilVals).toFixed(1)}%</strong> (${Math.min(...soilVals, 0)}–${Math.max(...soilVals, 0)}%) •
      Temperature: <strong>${avg(tempVals).toFixed(1)} °C</strong> •
      Humidity: <strong>${avg(humVals).toFixed(1)}%</strong>
    </p>
  `;

  document.querySelector("#telemetryTable tbody").innerHTML = filteredRecords
    .map(
      (r) => `
      <tr>
        <td>${r.timestamp}</td>
        <td>${r.crop_row_id}</td>
        <td>${r.plant_stop_id}</td>
        <td>${r.soil_moisture_pct}%</td>
        <td>${r.temperature_c} °C</td>
        <td>${r.humidity_pct}%</td>
        <td>${r.riped_detected ? "Yes" : "No"}</td>
        <td>${r.unriped_detected ? "Yes" : "No"}</td>
        <td><strong>${r.infection_severity_pct}%</strong></td>
        <td>${r.action_taken}</td>
      </tr>`
    )
    .join("");
}

function exportCsv() {
  const headers = [
    "Timestamp", "Crop Row ID", "Plant Stop ID", "Soil Moisture (%)",
    "Temperature (C)", "Humidity (%)", "Riped Fruits Detected",
    "Unriped Fruits Detected", "Infection Severity (%)", "Action Taken",
  ];
  const rows = filteredRecords.map((r) => [
    r.timestamp, r.crop_row_id, r.plant_stop_id, `${r.soil_moisture_pct}%`,
    r.temperature_c, `${r.humidity_pct}%`, r.riped_detected ? "Yes" : "No",
    r.unriped_detected ? "Yes" : "No", `${r.infection_severity_pct}%`, r.action_taken,
  ]);
  const csv = [headers, ...rows].map((row) => row.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "agri-vision-telemetry.csv";
  a.click();
}

function applyLanguage() {
  const dict = I18N[currentLang];
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.dataset.i18n;
    if (dict[key]) el.textContent = dict[key];
  });
  document.getElementById("langBtn").textContent = currentLang === "en" ? "KN" : "EN";
}

function renderAll() {
  renderKPIs();
  renderBars();
  renderRowCards();
  renderAlerts();
  renderReports();
}

function setupEvents() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  document.getElementById("applyFiltersBtn").addEventListener("click", applyFilters);
  document.getElementById("resetFiltersBtn").addEventListener("click", () => {
    document.getElementById("filterRow").value = "all";
    document.getElementById("filterLevel").value = "all";
    applyFilters();
  });

  document.getElementById("refreshBtn").addEventListener("click", async () => {
    await loadData();
    populateRowFilter();
    applyFilters();
  });

  document.getElementById("themeBtn").addEventListener("click", () => {
    document.body.classList.toggle("dark");
  });

  document.getElementById("langBtn").addEventListener("click", () => {
    currentLang = currentLang === "en" ? "kn" : "en";
    applyLanguage();
  });

  document.querySelectorAll("#alertFilterChips .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll("#alertFilterChips .chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      currentAlertFilter = chip.dataset.filter;
      renderAlerts();
    });
  });

  document.getElementById("exportCsvBtn").addEventListener("click", exportCsv);
  document.getElementById("printPdfBtn").addEventListener("click", () => window.print());
}

(async function init() {
  setupEvents();
  await loadData();
  populateRowFilter();
  filteredRecords = [...allRecords];
  renderAll();
})();
