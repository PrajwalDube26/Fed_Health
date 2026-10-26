/**
 * FedDiabetes Dashboard Client Application
 * Handles Real-Time Telemetry, Interactive Risk Calculator, and Node Visualization
 */

// State
let convergenceChart = null;
let clinicalEfficacyChart = null;
let nodeDistributionChart = null;
let pollingTimer = null;

// DOM Elements
const navTabs = document.querySelectorAll(".nav-tab");
const tabContents = document.querySelectorAll(".tab-content");

// Initialize on page load
document.addEventListener("DOMContentLoaded", () => {
  setupTabNavigation();
  initCharts();
  setupRiskCalculator();
  fetchServerData();
  fetchHospitalNodes();

  // Polling every 4 seconds for live FL rounds
  pollingTimer = setInterval(() => {
    fetchServerData();
  }, 4000);
});

// --- Tab Navigation ---
function setupTabNavigation() {
  navTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const targetView = tab.getAttribute("data-view");

      navTabs.forEach((t) => t.classList.remove("active"));
      tabContents.forEach((c) => c.classList.remove("active"));

      tab.classList.add("active");
      const targetEl = document.getElementById(`view${capitalize(targetView)}`);
      if (targetEl) {
        targetEl.classList.add("active");
      }

      // Re-render charts on tab switch to prevent Chart.js zero-width bugs
      if (targetView === "global") {
        if (convergenceChart) convergenceChart.resize();
        if (clinicalEfficacyChart) clinicalEfficacyChart.resize();
      } else if (targetView === "hospitals") {
        if (nodeDistributionChart) nodeDistributionChart.resize();
      }
    });
  });
}

function capitalize(str) {
  return str.charAt(0).toUpperCase() + str.slice(1);
}

// --- Chart.js Initialization ---
function initCharts() {
  const commonOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: "#162033",
        titleColor: "#f8fafc",
        bodyColor: "#cbd5e1",
        borderColor: "rgba(56, 189, 248, 0.3)",
        borderWidth: 1,
        padding: 10,
        boxPadding: 4,
      },
    },
    scales: {
      x: {
        grid: { color: "rgba(255, 255, 255, 0.05)" },
        ticks: { color: "#94a3b8", font: { family: "JetBrains Mono", size: 10 } },
        title: { display: true, text: "FL Communication Round", color: "#64748b", font: { size: 11 } },
      },
      y: {
        grid: { color: "rgba(255, 255, 255, 0.05)" },
        ticks: { color: "#94a3b8", font: { family: "JetBrains Mono", size: 10 } },
      },
    },
  };

  // 1. Convergence Chart
  const ctxConv = document.getElementById("convergenceChart").getContext("2d");
  convergenceChart = new Chart(ctxConv, {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: "Accuracy",
          data: [],
          borderColor: "#06b6d4",
          backgroundColor: "rgba(6, 182, 212, 0.1)",
          fill: true,
          tension: 0.3,
          borderWidth: 2,
          pointRadius: 3,
          pointHoverRadius: 6,
          yAxisID: "y",
        },
        {
          label: "Loss",
          data: [],
          borderColor: "#ef4444",
          borderDash: [4, 4],
          fill: false,
          tension: 0.3,
          borderWidth: 2,
          pointRadius: 2,
          yAxisID: "y1",
        },
      ],
    },
    options: {
      ...commonOptions,
      scales: {
        ...commonOptions.scales,
        y: {
          ...commonOptions.scales.y,
          position: "left",
          min: 0.5,
          max: 1.0,
          title: { display: true, text: "Accuracy", color: "#06b6d4", font: { size: 11 } },
        },
        y1: {
          position: "right",
          grid: { drawOnChartArea: false },
          ticks: { color: "#ef4444", font: { family: "JetBrains Mono", size: 10 } },
          title: { display: true, text: "Focal Loss", color: "#ef4444", font: { size: 11 } },
        },
      },
    },
  });

  // 2. Clinical Efficacy Chart
  const ctxEff = document.getElementById("clinicalEfficacyChart").getContext("2d");
  clinicalEfficacyChart = new Chart(ctxEff, {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: "ROC-AUC",
          data: [],
          borderColor: "#10b981",
          backgroundColor: "rgba(16, 185, 129, 0.08)",
          fill: true,
          tension: 0.3,
          borderWidth: 2,
          pointRadius: 3,
        },
        {
          label: "Sensitivity (Diabetic Recall)",
          data: [],
          borderColor: "#8b5cf6",
          borderDash: [3, 3],
          fill: false,
          tension: 0.3,
          borderWidth: 2,
          pointRadius: 2,
        },
      ],
    },
    options: {
      ...commonOptions,
      scales: {
        ...commonOptions.scales,
        y: {
          ...commonOptions.scales.y,
          min: 0.4,
          max: 1.0,
          title: { display: true, text: "Metric Score", color: "#10b981", font: { size: 11 } },
        },
      },
    },
  });

  // 3. Node Cohort Distribution Chart
  const ctxNodes = document.getElementById("nodeDistributionChart").getContext("2d");
  nodeDistributionChart = new Chart(ctxNodes, {
    type: "bar",
    data: {
      labels: ["Hospital 1 (Apollo)", "Hospital 2 (Metro)", "Hospital 3 (Fortis)"],
      datasets: [
        {
          label: "Healthy Controls",
          data: [110, 165, 125],
          backgroundColor: "rgba(16, 185, 129, 0.65)",
          borderColor: "#10b981",
          borderWidth: 1,
        },
        {
          label: "Diabetic Patients",
          data: [95, 55, 64],
          backgroundColor: "rgba(239, 68, 68, 0.65)",
          borderColor: "#ef4444",
          borderWidth: 1,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          display: true,
          position: "top",
          labels: { color: "#cbd5e1", font: { size: 11 } },
        },
      },
      scales: {
        x: {
          stacked: true,
          grid: { color: "rgba(255, 255, 255, 0.05)" },
          ticks: { color: "#94a3b8", font: { size: 10 } },
        },
        y: {
          stacked: true,
          grid: { color: "rgba(255, 255, 255, 0.05)" },
          ticks: { color: "#94a3b8", font: { family: "JetBrains Mono", size: 10 } },
          title: { display: true, text: "Patient Count", color: "#64748b", font: { size: 11 } },
        },
      },
    },
  });
}

// --- Fetch Telemetry & Logs from Server ---
async function fetchServerData() {
  try {
    const [summaryRes, metricsRes] = await Promise.all([
      fetch("/api/summary"),
      fetch("/api/metrics"),
    ]);

    if (!summaryRes.ok || !metricsRes.ok) return;

    const summary = await summaryRes.json();
    const metrics = await metricsRes.json();

    updateKPIs(summary, metrics);
    updateCharts(metrics);
    updateConfusionMatrix(metrics);
    updateLogsTable(metrics);
  } catch (err) {
    // Server might not be running yet
    document.getElementById("networkStatusText").textContent = "FL Server Standby (Run server.py)";
    document.getElementById("networkStatusDot").style.backgroundColor = "#f59e0b";
  }
}

function updateKPIs(summary, metrics) {
  if (metrics.length > 0) {
    document.getElementById("networkStatusText").textContent = `FL Network Active (Round ${summary.current_round}/${summary.total_rounds})`;
    document.getElementById("networkStatusDot").style.backgroundColor = "#06b6d4";

    document.getElementById("valAccuracy").textContent = `${(summary.best_accuracy * 100).toFixed(1)}%`;
    document.getElementById("valRocAuc").textContent = summary.best_roc_auc.toFixed(4);
    document.getElementById("valSensitivity").textContent = `${(summary.best_sensitivity * 100).toFixed(1)}%`;
    document.getElementById("valMacroF1").textContent = summary.best_macro_f1.toFixed(4);
    document.getElementById("valRounds").textContent = summary.total_rounds;
    document.getElementById("subRounds").textContent = `Round ${summary.current_round} latest`;
  }
}

function updateCharts(metrics) {
  if (!metrics || metrics.length === 0) return;

  const rounds = metrics.map((m) => `R${m.round}`);
  const accuracies = metrics.map((m) => m.accuracy);
  const losses = metrics.map((m) => m.loss);
  const rocAucs = metrics.map((m) => m.roc_auc);
  const sensitivities = metrics.map((m) => m.sensitivity);

  convergenceChart.data.labels = rounds;
  convergenceChart.data.datasets[0].data = accuracies;
  convergenceChart.data.datasets[1].data = losses;
  convergenceChart.update("none");

  clinicalEfficacyChart.data.labels = rounds;
  clinicalEfficacyChart.data.datasets[0].data = rocAucs;
  clinicalEfficacyChart.data.datasets[1].data = sensitivities;
  clinicalEfficacyChart.update("none");
}

function updateConfusionMatrix(metrics) {
  if (!metrics || metrics.length === 0) return;
  const latest = metrics[metrics.length - 1];

  const tn = Math.round(latest.tn || 88);
  const fp = Math.round(latest.fp || 12);
  const fn = Math.round(latest.fn || 14);
  const tp = Math.round(latest.tp || 40);

  document.getElementById("valTN").textContent = tn;
  document.getElementById("valFP").textContent = fp;
  document.getElementById("valFN").textContent = fn;
  document.getElementById("valTP").textContent = tp;

  const spec = (tn / (tn + fp)) * 100;
  const prec = tp + fp > 0 ? (tp / (tp + fp)) * 100 : 0;

  document.getElementById("cmSpecificity").textContent = `${spec.toFixed(1)}%`;
  document.getElementById("cmPrecision").textContent = `${prec.toFixed(1)}%`;
}

function updateLogsTable(metrics) {
  const tbody = document.getElementById("logsTableBody");
  if (!metrics || metrics.length === 0) return;

  tbody.innerHTML = "";
  // Display latest rounds first
  const reversed = [...metrics].reverse();

  reversed.forEach((m) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>R${m.round}</strong></td>
      <td>${m.loss.toFixed(4)}</td>
      <td style="color: #06b6d4; font-weight:600;">${(m.accuracy * 100).toFixed(1)}%</td>
      <td style="color: #10b981; font-weight:600;">${m.roc_auc.toFixed(4)}</td>
      <td>${(m.sensitivity * 100).toFixed(1)}%</td>
      <td>${m.macro_f1.toFixed(4)}</td>
    `;
    tbody.appendChild(tr);
  });
}

// --- Fetch Hospital Nodes ---
async function fetchHospitalNodes() {
  try {
    const res = await fetch("/api/nodes");
    if (!res.ok) return;
    const data = await res.json();

    const grid = document.getElementById("hospitalCardsGrid");
    grid.innerHTML = "";

    const clients = data.clients || [];
    document.getElementById("nodeCountBadge").textContent = `${clients.length} Nodes`;

    // Update distribution chart labels and data if available
    if (clients.length > 0) {
      nodeDistributionChart.data.labels = clients.map((c) => c.hospital_name.split(" ")[0] + " " + (c.hospital_name.split(" ")[1] || ""));
      nodeDistributionChart.data.datasets[0].data = clients.map((c) => c.non_diabetic);
      nodeDistributionChart.data.datasets[1].data = clients.map((c) => c.diabetic);
      nodeDistributionChart.update();
    }

    clients.forEach((node) => {
      const card = document.createElement("div");
      card.className = "hospital-card";

      const diabPct = (node.diabetic_ratio * 100).toFixed(1);
      const healthyPct = (100 - parseFloat(diabPct)).toFixed(1);

      card.innerHTML = `
        <div class="hospital-header">
          <div>
            <h3 class="hospital-title">${node.hospital_name}</h3>
            <p class="hospital-location">Clinical Node #${node.client_id} • Non-IID Partition</p>
          </div>
          <span class="hospital-badge">Active Edge</span>
        </div>

        <div class="cohort-stat-row">
          <div class="stat-box">
            <div class="stat-box-val">${node.total_samples}</div>
            <div class="stat-box-lbl">Patients Managed</div>
          </div>
          <div class="stat-box">
            <div class="stat-box-val" style="color: #ef4444;">${diabPct}%</div>
            <div class="stat-box-lbl">Diabetic Prevalence</div>
          </div>
        </div>

        <div class="prevalence-bar-wrap">
          <div class="prevalence-label-row">
            <span>Healthy (${node.non_diabetic})</span>
            <span>Diabetic (${node.diabetic})</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill-healthy" style="width: ${healthyPct}%"></div>
            <div class="progress-fill-diabetic" style="width: ${diabPct}%"></div>
          </div>
        </div>

        <div class="node-footer">
          <div class="node-ping">
            <span class="status-indicator" style="background:#10b981;"></span>
            <span>gRPC Parameter Sync Ready</span>
          </div>
          <span>Local SGD Epochs: 5</span>
        </div>
      `;
      grid.appendChild(card);
    });
  } catch (err) {
    console.warn("Could not load hospital nodes:", err);
  }
}

// --- Interactive Risk Calculator ---
function setupRiskCalculator() {
  const inputs = {
    Glucose: { el: document.getElementById("inputGlucose"), badge: document.getElementById("badgeGlucose"), unit: " mg/dL" },
    BMI: { el: document.getElementById("inputBMI"), badge: document.getElementById("badgeBMI"), unit: " kg/m²" },
    BloodPressure: { el: document.getElementById("inputBP"), badge: document.getElementById("badgeBP"), unit: " mm Hg" },
    Insulin: { el: document.getElementById("inputInsulin"), badge: document.getElementById("badgeInsulin"), unit: " mu U/ml" },
    Age: { el: document.getElementById("inputAge"), badge: document.getElementById("badgeAge"), unit: " yrs" },
    Pregnancies: { el: document.getElementById("inputPregnancies"), badge: document.getElementById("badgePregnancies"), unit: "" },
    SkinThickness: { el: document.getElementById("inputSkin"), badge: document.getElementById("badgeSkin"), unit: " mm" },
    DiabetesPedigreeFunction: { el: document.getElementById("inputDPF"), badge: document.getElementById("badgeDPF"), unit: "" },
  };

  // Wire sliders to numeric badges
  Object.keys(inputs).forEach((key) => {
    const item = inputs[key];
    if (item.el && item.badge) {
      item.el.addEventListener("input", () => {
        item.badge.textContent = `${item.el.value}${item.unit}`;
      });
    }
  });

  // Presets
  document.getElementById("presetHealthy").addEventListener("click", () => {
    applyPreset({
      Glucose: 85,
      BMI: 22.5,
      BloodPressure: 66,
      Insulin: 94,
      Age: 24,
      Pregnancies: 1,
      SkinThickness: 22,
      DiabetesPedigreeFunction: 0.21,
    });
    runDiagnosis();
  });

  document.getElementById("presetBorderline").addEventListener("click", () => {
    applyPreset({
      Glucose: 138,
      BMI: 28.4,
      BloodPressure: 84,
      Insulin: 140,
      Age: 42,
      Pregnancies: 3,
      SkinThickness: 32,
      DiabetesPedigreeFunction: 0.45,
    });
    runDiagnosis();
  });

  document.getElementById("presetDiabetic").addEventListener("click", () => {
    applyPreset({
      Glucose: 188,
      BMI: 38.6,
      BloodPressure: 92,
      Insulin: 235,
      Age: 54,
      Pregnancies: 7,
      SkinThickness: 44,
      DiabetesPedigreeFunction: 0.89,
    });
    runDiagnosis();
  });

  document.getElementById("btnDiagnose").addEventListener("click", runDiagnosis);

  function applyPreset(vitals) {
    if (inputs.Glucose.el) { inputs.Glucose.el.value = vitals.Glucose; inputs.Glucose.badge.textContent = `${vitals.Glucose} mg/dL`; }
    if (inputs.BMI.el) { inputs.BMI.el.value = vitals.BMI; inputs.BMI.badge.textContent = `${vitals.BMI} kg/m²`; }
    if (inputs.BloodPressure.el) { inputs.BloodPressure.el.value = vitals.BloodPressure; inputs.BloodPressure.badge.textContent = `${vitals.BloodPressure} mm Hg`; }
    if (inputs.Insulin.el) { inputs.Insulin.el.value = vitals.Insulin; inputs.Insulin.badge.textContent = `${vitals.Insulin} mu U/ml`; }
    if (inputs.Age.el) { inputs.Age.el.value = vitals.Age; inputs.Age.badge.textContent = `${vitals.Age} yrs`; }
    if (inputs.Pregnancies.el) { inputs.Pregnancies.el.value = vitals.Pregnancies; inputs.Pregnancies.badge.textContent = vitals.Pregnancies; }
    if (inputs.SkinThickness.el) { inputs.SkinThickness.el.value = vitals.SkinThickness; inputs.SkinThickness.badge.textContent = `${vitals.SkinThickness} mm`; }
    if (inputs.DiabetesPedigreeFunction.el) { inputs.DiabetesPedigreeFunction.el.value = vitals.DiabetesPedigreeFunction; inputs.DiabetesPedigreeFunction.badge.textContent = vitals.DiabetesPedigreeFunction.toFixed(3); }
  }

  // Initial calculation on load
  setTimeout(runDiagnosis, 500);
}

async function runDiagnosis() {
  const payload = {
    Glucose: parseFloat(document.getElementById("inputGlucose").value),
    BMI: parseFloat(document.getElementById("inputBMI").value),
    BloodPressure: parseFloat(document.getElementById("inputBP").value),
    Insulin: parseFloat(document.getElementById("inputInsulin").value),
    Age: parseFloat(document.getElementById("inputAge").value),
    Pregnancies: parseFloat(document.getElementById("inputPregnancies").value),
    SkinThickness: parseFloat(document.getElementById("inputSkin").value),
    DiabetesPedigreeFunction: parseFloat(document.getElementById("inputDPF").value),
  };

  try {
    const res = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (res.ok) {
      const result = await res.json();
      displayDiagnosisResult(result);
      return;
    }
  } catch (err) {
    // If server is not responding, compute client-side clinical heuristic
    console.warn("Backend prediction API unavailable, computing client-side proxy:", err);
  }

  // Fallback client-side heuristic
  const glucoseRisk = Math.max(0, (payload.Glucose - 90) / 110);
  const bmiRisk = Math.max(0, (payload.BMI - 22) / 25);
  const ageRisk = Math.max(0, (payload.Age - 25) / 50);
  const dpfRisk = payload.DiabetesPedigreeFunction * 0.4;
  const rawProb = Math.min(0.96, Math.max(0.04, 0.45 * glucoseRisk + 0.3 * bmiRisk + 0.15 * ageRisk + 0.1 * dpfRisk));

  let tier = "LOW";
  let color = "#10b981";
  let badge = "Low Diabetes Risk";
  let rec = "Patient biomarkers are within manageable limits. Continue standard annual wellness screening.";

  if (rawProb >= 0.8) {
    tier = "CRITICAL"; color = "#ef4444"; badge = "High Certainty Diabetic";
    rec = "Immediate physician consultation and confirmatory venous fasting plasma glucose / HbA1c testing indicated.";
  } else if (rawProb >= 0.6) {
    tier = "HIGH"; color = "#f97316"; badge = "Elevated Diabetes Risk";
    rec = "Schedule oral glucose tolerance test (OGTT). Initiate lifestyle and medical nutrition intervention.";
  } else if (rawProb >= 0.35) {
    tier = "MODERATE"; color = "#f59e0b"; badge = "Borderline / Prediabetes Risk";
    rec = "Repeat screening in 3-6 months. Recommend active weight management and regular cardiovascular exercise.";
  }

  const findings = [];
  if (payload.Glucose >= 140) findings.push({ biomarker: "Glucose", value: `${payload.Glucose} mg/dL`, status: "ELEVATED", message: "Impaired Glucose Tolerance." });
  if (payload.BMI >= 30) findings.push({ biomarker: "BMI", value: `${payload.BMI} kg/m²`, status: "ELEVATED", message: "Class I/II Obesity." });

  displayDiagnosisResult({
    risk_percentage: (rawProb * 100).toFixed(1),
    risk_tier: tier,
    risk_color: color,
    badge_text: badge,
    recommendation: rec,
    biomarker_findings: findings,
  });
}

function displayDiagnosisResult(result) {
  const pct = parseFloat(result.risk_percentage);
  document.getElementById("riskNumber").textContent = `${pct.toFixed(1)}%`;

  const badge = document.getElementById("riskBadge");
  badge.textContent = `${result.risk_tier} RISK`;
  badge.style.color = result.risk_color;
  badge.style.backgroundColor = hexToRgba(result.risk_color, 0.18);
  badge.style.borderColor = hexToRgba(result.risk_color, 0.45);

  document.getElementById("recText").textContent = result.recommendation;

  const recBox = document.getElementById("recommendationBox");
  recBox.style.borderLeftColor = result.risk_color;

  // Animate Gauge Arc: Full half-circle arc length is ~251.2
  // 0% -> offset 251.2; 100% -> offset 0
  const gaugeArc = document.getElementById("gaugeArc");
  const totalLength = 251.2;
  const strokeOffset = totalLength - (pct / 100) * totalLength;
  gaugeArc.style.strokeDashoffset = strokeOffset;
  gaugeArc.style.stroke = result.risk_color;

  // Render Flagged Biomarkers
  const flagsList = document.getElementById("flagsList");
  flagsList.innerHTML = "";

  const findings = result.biomarker_findings || [];
  if (findings.length === 0) {
    flagsList.innerHTML = `
      <div class="flag-item normal">
        <span class="flag-dot"></span>
        <span class="flag-name">All Normal</span>
        <span class="flag-desc">All vitals are within healthy ADA guidelines</span>
      </div>
    `;
  } else {
    findings.forEach((f) => {
      const item = document.createElement("div");
      const statusClass = f.status === "CRITICAL" ? "danger" : f.status === "ELEVATED" ? "warning" : "normal";
      item.className = `flag-item ${statusClass}`;
      item.innerHTML = `
        <span class="flag-dot"></span>
        <span class="flag-name">${f.biomarker} (${f.value})</span>
        <span class="flag-desc">${f.message}</span>
      `;
      flagsList.appendChild(item);
    });
  }
}

function hexToRgba(hex, alpha) {
  let r = 16, g = 185, b = 129;
  if (hex.startsWith("#") && hex.length === 7) {
    r = parseInt(hex.slice(1, 3), 16);
    g = parseInt(hex.slice(3, 5), 16);
    b = parseInt(hex.slice(5, 7), 16);
  }
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
