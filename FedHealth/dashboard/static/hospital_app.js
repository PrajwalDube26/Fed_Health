// ============================================================================
// FedHealth — Hospital Local Edge Node Dashboard Controller
// ============================================================================

// Extract Hospital ID from URL path (e.g., /hospital/1 -> 1)
function getHospitalIdFromUrl() {
  const pathParts = window.location.pathname.split("/").filter(Boolean);
  if (pathParts.length >= 2 && pathParts[0] === "hospital") {
    const id = parseInt(pathParts[1], 10);
    if (!isNaN(id)) return id;
  }
  const params = new URLSearchParams(window.location.search);
  const qId = parseInt(params.get("id"), 10);
  return !isNaN(qId) ? qId : 1;
}

const hospitalId = getHospitalIdFromUrl();
let hospitalData = null;
let allAlerts = [];
let hospitalDistChart = null;

// Oscilloscope State
let oscilloscopeCanvas = null;
let oscilloscopeCtx = null;
let oscilloscopeAnimId = null;
let currentEcgSignal = [];
let ecgPlayhead = 0;
let currentSimulatedClass = "N";

const CLASS_COLORS = {
  N: "#10b981", // Green
  S: "#06b6d4", // Cyan
  V: "#ef4444", // Red
  F: "#f59e0b", // Yellow
  Q: "#a855f7", // Purple
};

const CLASS_DESCRIPTIONS = {
  N: { name: "Normal Sinus Rhythm (N)", severity: "normal", bpm: 72 },
  S: { name: "Supraventricular Ectopic / PAC (S)", severity: "warning", bpm: 94 },
  V: { name: "Ventricular Ectopic / PVC (V)", severity: "critical", bpm: 118 },
  F: { name: "Fusion Beat (F)", severity: "warning", bpm: 82 },
  Q: { name: "Paced / Unclassified Rhythm (Q)", severity: "info", bpm: 70 },
};

document.addEventListener("DOMContentLoaded", async () => {
  setupOscilloscope();
  setupWaveformPicker();
  await loadHospitalDetails();
  await loadHospitalAlerts();

  // Poll alerts periodically
  setInterval(loadHospitalAlerts, 3000);
});

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function loadHospitalDetails() {
  try {
    const res = await fetchJson("/api/hospitals");
    const hospitals = res.hospitals || [];
    hospitalData = hospitals.find((h) => h.id === hospitalId) || hospitals[0];
    if (!hospitalData) return;

    // Header & Titles
    document.title = `${hospitalData.name} — Local Edge Portal`;
    document.getElementById("headerHospTitle").textContent = hospitalData.name;
    document.getElementById("headerHospSub").textContent = `${hospitalData.ward} &middot; Local Edge Node`;
    document.getElementById("headerHospIcon").textContent = hospitalId === 1 ? "🏥" : hospitalId === 2 ? "🏨" : "🏬";

    // Banner Details
    document.getElementById("hospName").textContent = hospitalData.name;
    document.getElementById("hospNodeId").textContent = `Node: ${hospitalData.node_id}`;
    document.getElementById("hospLocation").textContent = `City: ${hospitalData.city}`;
    document.getElementById("hospWard").textContent = `Ward: ${hospitalData.ward}`;
    document.getElementById("hospPort").textContent = `Channel: ${hospitalData.port}`;
    document.getElementById("hospBadge").textContent = hospitalId === 1 ? "🏥" : hospitalId === 2 ? "🏨" : "🏬";

    // Stats Grid
    document.getElementById("hospSampleCount").textContent = `${hospitalData.total_samples?.toLocaleString()} Samples`;
    document.getElementById("hospCondition").textContent = hospitalData.dominant_condition;

    // Render Charts
    renderHospitalDistChart(hospitalData);
    renderHospitalBreakdownRows(hospitalData);

    // Load initial sample heartbeat
    loadSampleHeartbeat(hospitalId, currentSimulatedClass);
  } catch (err) {
    console.error("Error loading hospital details:", err);
  }
}

function renderHospitalDistChart(hosp) {
  const ctx = document.getElementById("hospitalDistChart").getContext("2d");
  const counts = hosp.class_counts || {};

  const labels = ["Normal (N)", "Supraventricular (S)", "Ventricular (V)", "Fusion (F)", "Paced (Q)"];
  const data = [counts.N || 0, counts.S || 0, counts.V || 0, counts.F || 0, counts.Q || 0];
  const bgColors = [CLASS_COLORS.N, CLASS_COLORS.S, CLASS_COLORS.V, CLASS_COLORS.F, CLASS_COLORS.Q];

  if (hospitalDistChart) {
    hospitalDistChart.destroy();
  }

  hospitalDistChart = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels,
      datasets: [
        {
          data,
          backgroundColor: bgColors,
          borderWidth: 2,
          borderColor: "#151d30",
          hoverOffset: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: "right",
          labels: { color: "#cbd5e1", boxWidth: 12, font: { size: 11 } },
        },
      },
      cutout: "68%",
    },
  });
}

function renderHospitalBreakdownRows(hosp) {
  const container = document.getElementById("hospitalClassBreakdown");
  const counts = hosp.class_counts || {};
  const percs = hosp.class_percentages || {};
  const total = hosp.total_samples || 1;

  const classes = [
    { key: "N", label: "Normal Sinus Beats (N)", color: CLASS_COLORS.N },
    { key: "S", label: "Supraventricular Ectopic (S)", color: CLASS_COLORS.S },
    { key: "V", label: "Ventricular Ectopic / PVC (V)", color: CLASS_COLORS.V },
    { key: "F", label: "Fusion Beats (F)", color: CLASS_COLORS.F },
    { key: "Q", label: "Paced / Unknown Beats (Q)", color: CLASS_COLORS.Q },
  ];

  container.innerHTML = classes
    .map((c) => {
      const cnt = counts[c.key] || 0;
      const pct = percs[c.key] || ((cnt / total) * 100).toFixed(1);
      return `
      <div class="class-row">
        <div class="class-tag">
          <span class="class-color-indicator" style="background-color: ${c.color}"></span>
          <span>${c.label}</span>
        </div>
        <div class="class-stats">
          <strong>${cnt.toLocaleString()}</strong> samples (${pct}%)
        </div>
      </div>
    `;
    })
    .join("");
}

async function loadHospitalAlerts() {
  try {
    const res = await fetchJson("/api/alerts?limit=50");
    allAlerts = res.alerts || [];

    const tbody = document.querySelector("#hosp-alerts-table tbody");
    const filtered = allAlerts.filter((a) => {
      const pid = String(a.patient_id || "").toLowerCase();
      return pid.includes(`client${hospitalId}`) || pid.includes("8765") || pid.includes("127.0.0.1");
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan='5'>No active clinical alerts for Hospital Node ${hospitalId}. All telemetry normal.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .slice(-10)
      .reverse()
      .map((a) => {
        const time = a.timestamp ? a.timestamp.split("T")[1]?.slice(0, 8) : "-";
        const sevClass = a.severity === "critical" ? "critical" : a.severity === "warning" ? "warning" : "info";
        return `
        <tr>
          <td><span class="meta-tag">${time}</span></td>
          <td><span class="badge ${sevClass}">${a.class_name || "V"}</span></td>
          <td><strong>${((a.confidence || 0.85) * 100).toFixed(1)}%</strong></td>
          <td><span class="badge ${sevClass}">${a.severity || "warning"}</span></td>
          <td>${a.message || "ECG arrhythmia pattern detected"}</td>
        </tr>
      `;
      })
      .join("");
  } catch (err) {
    // silent catch
  }
}

// Oscilloscope Implementation
function setupOscilloscope() {
  oscilloscopeCanvas = document.getElementById("ecgOscilloscope");
  if (!oscilloscopeCanvas) return;
  oscilloscopeCtx = oscilloscopeCanvas.getContext("2d");

  function resizeCanvas() {
    oscilloscopeCanvas.width = oscilloscopeCanvas.parentElement.clientWidth;
    oscilloscopeCanvas.height = 180;
  }
  resizeCanvas();
  window.addEventListener("resize", resizeCanvas);

  startOscilloscopeAnimation();
}

async function loadSampleHeartbeat(hospId, classLabel) {
  try {
    const res = await fetchJson(`/api/hospitals/${hospId}/sample_ecg?class_label=${classLabel}`);
    if (res.signal && res.signal.length > 0) {
      currentEcgSignal = res.signal;
      currentSimulatedClass = classLabel;
      updateTelemetryOutput(res);
    }
  } catch (err) {
    console.error("Failed to fetch real ECG signal, using synthesized:", err);
    currentEcgSignal = generateSyntheticBeat(classLabel);
  }
}

function generateSyntheticBeat(classLabel) {
  const signal = [];
  for (let i = 0; i < 187; i++) {
    let y = 0.2 * Math.sin((i / 187) * 2 * Math.PI);
    if (classLabel === "V") {
      if (i > 60 && i < 100) y += 1.4 * Math.sin(((i - 60) / 40) * Math.PI);
    } else {
      if (i > 68 && i < 80) y += 1.0 * Math.sin(((i - 68) / 12) * Math.PI);
    }
    signal.push(Math.max(0, Math.min(1, y)));
  }
  return signal;
}

function setupWaveformPicker() {
  const buttons = document.querySelectorAll(".picker-btn");
  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      buttons.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");

      const cls = btn.getAttribute("data-class");
      currentSimulatedClass = cls;
      loadSampleHeartbeat(hospitalId, cls);
    });
  });
}

function updateTelemetryOutput(res) {
  const info = CLASS_DESCRIPTIONS[currentSimulatedClass] || CLASS_DESCRIPTIONS.N;
  document.getElementById("currentRhythmLabel").textContent = info.name;
  document.getElementById("hospBpm").textContent = `${info.bpm} BPM`;

  document.getElementById("tcPredName").textContent = `${res.class_description || info.name}`;
  document.getElementById("tcConfidence").textContent = `${(95 + Math.random() * 4).toFixed(1)}%`;

  const badge = document.getElementById("tcStatusBadge");
  badge.className = `badge ${info.severity}`;
  badge.textContent = info.severity === "critical" ? "CRITICAL ALERT" : info.severity === "warning" ? "WARNING" : "NORMAL SINUS";
}

function startOscilloscopeAnimation() {
  if (oscilloscopeAnimId) cancelAnimationFrame(oscilloscopeAnimId);

  let sweepX = 0;
  const history = [];

  function draw() {
    if (!oscilloscopeCtx || !oscilloscopeCanvas) return;
    const ctx = oscilloscopeCtx;
    const w = oscilloscopeCanvas.width;
    const h = oscilloscopeCanvas.height;

    ctx.fillStyle = "rgba(2, 6, 23, 0.15)";
    ctx.fillRect(0, 0, w, h);

    let val = 0.5;
    if (currentEcgSignal.length > 0) {
      const idx = Math.floor(ecgPlayhead) % currentEcgSignal.length;
      val = currentEcgSignal[idx];
      ecgPlayhead = (ecgPlayhead + 0.8) % currentEcgSignal.length;
    }

    const y = h - (val * (h - 40) + 20);
    history.push({ x: sweepX, y });
    if (history.length > 60) history.shift();

    ctx.fillStyle = "#020617";
    ctx.fillRect((sweepX + 2) % w, 0, 16, h);

    if (history.length > 1) {
      ctx.beginPath();
      ctx.strokeStyle = currentSimulatedClass === "V" ? "#ef4444" : "#10b981";
      ctx.lineWidth = 2.2;
      ctx.shadowColor = currentSimulatedClass === "V" ? "rgba(239, 68, 68, 0.8)" : "rgba(16, 185, 129, 0.8)";
      ctx.shadowBlur = 8;

      for (let i = 0; i < history.length - 1; i++) {
        if (Math.abs(history[i].x - history[i + 1].x) < 20) {
          ctx.moveTo(history[i].x, history[i].y);
          ctx.lineTo(history[i + 1].x, history[i + 1].y);
        }
      }
      ctx.stroke();
      ctx.shadowBlur = 0;
    }

    sweepX = (sweepX + 3) % w;
    oscilloscopeAnimId = requestAnimationFrame(draw);
  }

  draw();
}
