"use strict";

const PATIENT_ID_REGEX = /^[A-Za-z0-9_-]{1,64}$/;
const MAX_DESCRIPTION_LENGTH = 500;
const TREND_DAYS = 30;
const DEMO_PATIENT_ID = "PAT001";

const state = {
  patientId: DEMO_PATIENT_ID,
  selectedSeverity: 5,
  isSubmitting: false,
  chartInstance: null,
};

const dom = {
  activePatientBadge: document.getElementById("activePatientBadge"),
  demoDataBadge: document.getElementById("demoDataBadge"),
  patientSwitchForm: document.getElementById("patientSwitchForm"),
  patientSelectorInput: document.getElementById("patientSelectorInput"),
  loadPatientBtn: document.getElementById("loadPatientBtn"),

  feedbackBanner: document.getElementById("feedbackBanner"),
  feedbackMessage: document.getElementById("feedbackMessage"),
  dismissFeedbackBtn: document.getElementById("dismissFeedbackBtn"),

  statTotalEntries: document.getElementById("statTotalEntries"),
  statAverageSeverity: document.getElementById("statAverageSeverity"),
  statAverageSubtext: document.getElementById("statAverageSubtext"),
  statHighestSeverity: document.getElementById("statHighestSeverity"),
  statHighestSubtext: document.getElementById("statHighestSubtext"),
  statRecentSymptom: document.getElementById("statRecentSymptom"),
  statRecentTime: document.getElementById("statRecentTime"),

  symptomForm: document.getElementById("symptomForm"),
  formPatientId: document.getElementById("formPatientId"),
  symptomDescription: document.getElementById("symptomDescription"),
  descCharCount: document.getElementById("descCharCount"),
  severityButtons: Array.from(document.querySelectorAll(".severity-pill")),
  severityCategoryBadge: document.getElementById("severityCategoryBadge"),
  formError: document.getElementById("formError"),
  submitSymptomBtn: document.getElementById("submitSymptomBtn"),

  chartLoadingState: document.getElementById("chartLoadingState"),
  chartErrorState: document.getElementById("chartErrorState"),
  chartErrorText: document.getElementById("chartErrorText"),
  retryChartBtn: document.getElementById("retryChartBtn"),
  chartEmptyState: document.getElementById("chartEmptyState"),
  chartCanvasWrapper: document.getElementById("chartCanvasWrapper"),
  severityTrendChart: document.getElementById("severityTrendChart"),

  historyCountBadge: document.getElementById("historyCountBadge"),
  refreshBtn: document.getElementById("refreshBtn"),
  historyLoadingState: document.getElementById("historyLoadingState"),
  historyErrorState: document.getElementById("historyErrorState"),
  historyErrorText: document.getElementById("historyErrorText"),
  retryHistoryBtn: document.getElementById("retryHistoryBtn"),
  historyEmptyState: document.getElementById("historyEmptyState"),
  historyTableWrapper: document.getElementById("historyTableWrapper"),
  historyTableBody: document.getElementById("historyTableBody"),

  printSummaryBtn: document.getElementById("printSummaryBtn"),
};

function getSeverityMeta(severity) {
  if (severity <= 3) {
    return { label: "Mild", cssClass: "severity-mild" };
  }
  if (severity <= 6) {
    return { label: "Moderate", cssClass: "severity-moderate" };
  }
  if (severity <= 8) {
    return { label: "High", cssClass: "severity-high" };
  }
  return { label: "Severe", cssClass: "severity-severe" };
}

function isValidPatientId(patientId) {
  return typeof patientId === "string" && PATIENT_ID_REGEX.test(patientId);
}

function formatUtcDate(isoTimestamp) {
  const date = new Date(isoTimestamp);
  if (Number.isNaN(date.getTime())) {
    return "Invalid date";
  }
  return date.toLocaleDateString("en-US", {
    timeZone: "UTC",
    year: "numeric",
    month: "short",
    day: "2-digit",
  });
}

function formatUtcTime(isoTimestamp) {
  const date = new Date(isoTimestamp);
  if (Number.isNaN(date.getTime())) {
    return "Invalid time";
  }
  const timeStr = date.toLocaleTimeString("en-US", {
    timeZone: "UTC",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
  return `${timeStr} UTC`;
}

function formatShortChartDate(isoDateStr) {
  const parts = isoDateStr.split("-");
  if (parts.length !== 3) {
    return isoDateStr;
  }
  const date = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
  return date.toLocaleDateString("en-US", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
  });
}

function showBanner(type, message) {
  dom.feedbackMessage.textContent = message;
  dom.feedbackBanner.classList.remove("hidden", "success", "error");
  dom.feedbackBanner.classList.add(type);
}

function hideBanner() {
  dom.feedbackBanner.classList.add("hidden");
  dom.feedbackMessage.textContent = "";
}

function showFormError(message) {
  dom.formError.textContent = message;
  dom.formError.classList.remove("hidden");
}

function clearFormError() {
  dom.formError.textContent = "";
  dom.formError.classList.add("hidden");
}

function syncSeverityUI(value) {
  const numeric = Number(value);
  if (!Number.isInteger(numeric) || numeric < 1 || numeric > 10) {
    return;
  }
  state.selectedSeverity = numeric;
  const meta = getSeverityMeta(numeric);

  dom.severityButtons.forEach((btn) => {
    const isMatch = Number(btn.dataset.severity) === numeric;
    btn.classList.toggle("active", isMatch);
    btn.setAttribute("aria-checked", String(isMatch));
    btn.tabIndex = isMatch ? 0 : -1;
  });

  dom.severityCategoryBadge.textContent = `${numeric} — ${meta.label}`;
  dom.severityCategoryBadge.className = `severity-badge ${meta.cssClass}`;
}

function syncPatientUI(patientId) {
  state.patientId = patientId;
  dom.activePatientBadge.textContent = patientId;
  dom.patientSelectorInput.value = patientId;
  dom.formPatientId.value = patientId;
  if (dom.demoDataBadge) {
    dom.demoDataBadge.classList.toggle("hidden", patientId !== DEMO_PATIENT_ID);
  }
}

async function fetchJson(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (_networkErr) {
    throw new Error("Network connection failed. Please check that the HealthTrack server is running.");
  }

  let data = null;
  try {
    data = await response.json();
  } catch (_parseErr) {
    data = null;
  }

  if (!response.ok) {
    const serverMessage = data && data.error ? data.error : `Request failed with HTTP ${response.status}.`;
    throw new Error(serverMessage);
  }

  if (data === null) {
    throw new Error("Received an unexpected empty response from the server.");
  }

  return data;
}

function renderSummaryCards(symptoms) {
  const total = symptoms.length;
  dom.statTotalEntries.textContent = String(total);

  if (total === 0) {
    dom.statAverageSeverity.textContent = "—";
    dom.statAverageSubtext.textContent = "No entries recorded yet";
    dom.statHighestSeverity.textContent = "—";
    dom.statHighestSubtext.textContent = "No entries recorded yet";
    dom.statRecentSymptom.textContent = "No entries recorded";
    dom.statRecentTime.textContent = "Log a symptom to get started";
    return;
  }

  let sumSeverity = 0;
  let maxSeverity = symptoms[0].severity;
  for (const item of symptoms) {
    sumSeverity += item.severity;
    if (item.severity > maxSeverity) {
      maxSeverity = item.severity;
    }
  }

  const avg = (sumSeverity / total).toFixed(1);
  const avgMeta = getSeverityMeta(Math.round(Number(avg)));
  dom.statAverageSeverity.textContent = `${avg} / 10`;
  dom.statAverageSubtext.textContent = `Typical level: ${avgMeta.label}`;

  const highMeta = getSeverityMeta(maxSeverity);
  dom.statHighestSeverity.textContent = `${maxSeverity} / 10`;
  dom.statHighestSubtext.textContent = `Peak classification: ${highMeta.label}`;

  const latest = symptoms[symptoms.length - 1];
  dom.statRecentSymptom.textContent = latest.symptom_description;
  dom.statRecentTime.textContent = `${formatUtcDate(latest.timestamp)} at ${formatUtcTime(latest.timestamp)} (Severity ${latest.severity}/10)`;
}

function setHistoryView(mode, errorMessage = "") {
  dom.historyLoadingState.classList.toggle("hidden", mode !== "loading");
  dom.historyErrorState.classList.toggle("hidden", mode !== "error");
  dom.historyEmptyState.classList.toggle("hidden", mode !== "empty");
  dom.historyTableWrapper.classList.toggle("hidden", mode !== "table");

  if (mode === "error") {
    dom.historyErrorText.textContent = errorMessage;
  }
}

function renderHistoryTable(symptoms) {
  dom.historyTableBody.textContent = "";
  const count = symptoms.length;
  dom.historyCountBadge.textContent = `${count} ${count === 1 ? "record" : "records"}`;

  if (count === 0) {
    setHistoryView("empty");
    return;
  }

  const fragment = document.createDocumentFragment();
  for (const entry of symptoms) {
    const tr = document.createElement("tr");

    const idCell = document.createElement("td");
    idCell.className = "cell-id";
    idCell.textContent = `#${entry.id}`;

    const descCell = document.createElement("td");
    descCell.className = "cell-desc";
    descCell.textContent = entry.symptom_description;

    const sevCell = document.createElement("td");
    const badge = document.createElement("span");
    const meta = getSeverityMeta(entry.severity);
    badge.className = `severity-badge ${meta.cssClass}`;
    badge.textContent = `${entry.severity}/10 · ${meta.label}`;
    sevCell.appendChild(badge);

    const dateCell = document.createElement("td");
    dateCell.className = "cell-date";
    dateCell.textContent = formatUtcDate(entry.timestamp);
    dateCell.title = entry.timestamp;

    const timeCell = document.createElement("td");
    timeCell.className = "cell-time";
    timeCell.textContent = formatUtcTime(entry.timestamp);
    timeCell.title = entry.timestamp;

    tr.appendChild(idCell);
    tr.appendChild(descCell);
    tr.appendChild(sevCell);
    tr.appendChild(dateCell);
    tr.appendChild(timeCell);
    fragment.appendChild(tr);
  }

  dom.historyTableBody.appendChild(fragment);
  setHistoryView("table");
}

function setChartView(mode, errorMessage = "") {
  dom.chartLoadingState.classList.toggle("hidden", mode !== "loading");
  dom.chartErrorState.classList.toggle("hidden", mode !== "error");
  dom.chartEmptyState.classList.toggle("hidden", mode !== "empty");
  dom.chartCanvasWrapper.classList.toggle("hidden", mode !== "chart");

  if (mode === "error") {
    dom.chartErrorText.textContent = errorMessage;
  }
}

function renderTrendChart(trends) {
  if (!Array.isArray(trends) || trends.length === 0) {
    if (state.chartInstance) {
      state.chartInstance.destroy();
      state.chartInstance = null;
    }
    setChartView("empty");
    return;
  }

  if (typeof window.Chart === "undefined") {
    setChartView("error", "Chart visualization library could not be loaded. Please check your network connection.");
    return;
  }

  setChartView("chart");

  const labels = trends.map((point) => formatShortChartDate(point.date));
  const values = trends.map((point) => point.average_severity);

  if (state.chartInstance) {
    state.chartInstance.destroy();
  }

  const ctx = dom.severityTrendChart.getContext("2d");
  state.chartInstance = new window.Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Average Daily Severity",
          data: values,
          borderColor: "#2563eb",
          backgroundColor: "rgba(37, 99, 235, 0.12)",
          borderWidth: 2.5,
          pointBackgroundColor: "#0f2744",
          pointBorderColor: "#ffffff",
          pointBorderWidth: 2,
          pointRadius: 5,
          pointHoverRadius: 7,
          tension: 0.25,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: "index",
        intersect: false,
      },
      plugins: {
        legend: {
          display: false,
        },
        tooltip: {
          backgroundColor: "#0f2744",
          titleColor: "#ffffff",
          bodyColor: "#e2e8f0",
          padding: 10,
          cornerRadius: 8,
          callbacks: {
            title(items) {
              const idx = items[0].dataIndex;
              return `Date (UTC): ${trends[idx].date}`;
            },
            label(context) {
              const idx = context.dataIndex;
              const point = trends[idx];
              return [
                `Average Severity: ${point.average_severity} / 10`,
                `Recorded Entries: ${point.entry_count}`,
              ];
            },
          },
        },
      },
      scales: {
        x: {
          grid: {
            display: false,
          },
          ticks: {
            color: "#475569",
            maxRotation: 40,
            autoSkip: true,
          },
          title: {
            display: true,
            text: "Date (UTC)",
            color: "#334155",
            font: {
              weight: "600",
            },
          },
        },
        y: {
          min: 1,
          max: 10,
          ticks: {
            stepSize: 1,
            color: "#475569",
          },
          grid: {
            color: "#e2e8f0",
          },
          title: {
            display: true,
            text: "Average Severity (1–10)",
            color: "#334155",
            font: {
              weight: "600",
            },
          },
        },
      },
    },
  });
}

async function loadHistoryAndStats(patientId) {
  setHistoryView("loading");
  try {
    const payload = await fetchJson(`/api/patients/${encodeURIComponent(patientId)}/symptoms`);
    if (patientId !== state.patientId) {
      return { ok: true, stale: true };
    }
    const symptoms = Array.isArray(payload.symptoms) ? payload.symptoms : [];
    renderSummaryCards(symptoms);
    renderHistoryTable(symptoms);
    return { ok: true };
  } catch (err) {
    if (patientId !== state.patientId) {
      return { ok: true, stale: true };
    }
    renderSummaryCards([]);
    setHistoryView("error", err.message);
    return { ok: false, error: err.message };
  }
}

async function loadTrendData(patientId) {
  setChartView("loading");
  try {
    const payload = await fetchJson(
      `/api/patients/${encodeURIComponent(patientId)}/symptoms/trends?days=${TREND_DAYS}`
    );
    if (patientId !== state.patientId) {
      return { ok: true, stale: true };
    }
    const trends = Array.isArray(payload.trends) ? payload.trends : [];
    renderTrendChart(trends);
    return { ok: true };
  } catch (err) {
    if (patientId !== state.patientId) {
      return { ok: true, stale: true };
    }
    setChartView("error", err.message);
    return { ok: false, error: err.message };
  }
}

async function refreshDashboard(patientId) {
  const [historyResult, trendResult] = await Promise.all([
    loadHistoryAndStats(patientId),
    loadTrendData(patientId),
  ]);

  if (!historyResult.ok) {
    showBanner("error", `Failed to load patient records: ${historyResult.error}`);
  } else if (!trendResult.ok) {
    showBanner("error", `Symptom history loaded, but trend chart failed: ${trendResult.error}`);
  }
}

async function handlePatientSwitch(event) {
  event.preventDefault();
  hideBanner();

  const candidateId = dom.patientSelectorInput.value.trim();
  if (!isValidPatientId(candidateId)) {
    showBanner(
      "error",
      "Invalid Patient ID. Please use 1 to 64 letters, numbers, hyphens, or underscores."
    );
    dom.patientSelectorInput.focus();
    return;
  }

  syncPatientUI(candidateId);
  await refreshDashboard(candidateId);
}

async function handleSymptomSubmit(event) {
  event.preventDefault();
  if (state.isSubmitting) {
    return;
  }

  clearFormError();
  hideBanner();

  const patientId = dom.formPatientId.value.trim();
  const description = dom.symptomDescription.value.trim();
  const severity = state.selectedSeverity;

  if (!isValidPatientId(patientId)) {
    showFormError(
      "Please enter a valid Patient ID (1–64 characters: letters, numbers, hyphens, or underscores)."
    );
    dom.formPatientId.focus();
    return;
  }

  if (!description) {
    showFormError("Please enter a symptom description before submitting");
    dom.symptomDescription.focus();
    return;
  }

  if (description.length > MAX_DESCRIPTION_LENGTH) {
    showFormError(`Symptom description cannot exceed ${MAX_DESCRIPTION_LENGTH} characters.`);
    dom.symptomDescription.focus();
    return;
  }

  if (!Number.isInteger(severity) || severity < 1 || severity > 10) {
    showFormError("Severity must be a whole number between 1 and 10.");
    return;
  }

  state.isSubmitting = true;
  dom.submitSymptomBtn.disabled = true;
  dom.submitSymptomBtn.textContent = "Saving Symptom...";

  try {
    const result = await fetchJson(`/api/patients/${encodeURIComponent(patientId)}/symptoms`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        symptom_description: description,
        severity,
      }),
    });

    syncPatientUI(patientId);
    dom.symptomDescription.value = "";
    dom.descCharCount.textContent = `0 / ${MAX_DESCRIPTION_LENGTH}`;
    showBanner(
      "success",
      result.message
        ? `${result.message} for ${patientId} (Severity ${severity}/10).`
        : "Symptom logged successfully."
    );

    await refreshDashboard(patientId);
  } catch (err) {
    showFormError(err.message);
    showBanner("error", err.message);
  } finally {
    state.isSubmitting = false;
    dom.submitSymptomBtn.disabled = false;
    dom.submitSymptomBtn.textContent = "Log Symptom";
  }
}

function bindEvents() {
  dom.patientSwitchForm.addEventListener("submit", handlePatientSwitch);
  dom.symptomForm.addEventListener("submit", handleSymptomSubmit);

  dom.dismissFeedbackBtn.addEventListener("click", hideBanner);

  dom.symptomDescription.addEventListener("input", () => {
    const len = dom.symptomDescription.value.length;
    dom.descCharCount.textContent = `${len} / ${MAX_DESCRIPTION_LENGTH}`;
    if (!dom.formError.classList.contains("hidden")) {
      clearFormError();
    }
  });

  dom.formPatientId.addEventListener("input", () => {
    if (!dom.formError.classList.contains("hidden")) {
      clearFormError();
    }
  });

  dom.severityButtons.forEach((btn, idx) => {
    btn.addEventListener("click", () => {
      syncSeverityUI(btn.dataset.severity);
    });
    btn.addEventListener("keydown", (event) => {
      if (event.key === "ArrowRight" || event.key === "ArrowDown") {
        event.preventDefault();
        const nextBtn = dom.severityButtons[(idx + 1) % dom.severityButtons.length];
        syncSeverityUI(nextBtn.dataset.severity);
        nextBtn.focus();
      } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
        event.preventDefault();
        const prevBtn =
          dom.severityButtons[(idx - 1 + dom.severityButtons.length) % dom.severityButtons.length];
        syncSeverityUI(prevBtn.dataset.severity);
        prevBtn.focus();
      }
    });
  });

  dom.refreshBtn.addEventListener("click", () => {
    hideBanner();
    refreshDashboard(state.patientId);
  });

  dom.retryHistoryBtn.addEventListener("click", () => {
    loadHistoryAndStats(state.patientId);
  });

  dom.retryChartBtn.addEventListener("click", () => {
    loadTrendData(state.patientId);
  });

  dom.printSummaryBtn.addEventListener("click", () => {
    window.print();
  });
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  syncSeverityUI(5);
  syncPatientUI("PAT001");
  refreshDashboard("PAT001");
});
