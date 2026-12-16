let appData = null;
let currentWindow = null;

const DEFAULT_RECOVERY_THRESHOLD_HOURS = 48;
const STATUS_PRIORITY = {
  ready: 0,
  recovering: 1,
  resting: 2,
  done: 3
};

const CACHE_DATA_KEY = "pt_data_cache_v1";
const CACHE_BUILD_ID_KEY = "pt_build_id_v1";

function isValidAppData(parsed) {
  return Boolean(
    parsed &&
    typeof parsed === "object" &&
    Array.isArray(parsed.muscles) &&
    parsed.today_recommendation &&
    typeof parsed.today_recommendation === "object" &&
    typeof parsed.today_recommendation.headline === "string" &&
    typeof parsed.today_recommendation.summary === "string"
  );
}

function clearLocalCache() {
  try {
    localStorage.removeItem(CACHE_DATA_KEY);
    localStorage.removeItem(CACHE_BUILD_ID_KEY);
  } catch (_) {}
}

function readLocalCache() {
  try {
    const raw = localStorage.getItem(CACHE_DATA_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return isValidAppData(parsed) ? parsed : null;
  } catch (_) {
    return null;
  }
}

function writeLocalCache(data, buildId) {
  try {
    localStorage.setItem(CACHE_DATA_KEY, JSON.stringify(data));
    if (buildId) {
      localStorage.setItem(CACHE_BUILD_ID_KEY, buildId);
    } else {
      localStorage.removeItem(CACHE_BUILD_ID_KEY);
    }
  } catch (_) {
    // Ignore storage quota or private-mode restrictions
  }
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }
}

async function fetchRemoteBuildId() {
  try {
    const res = await fetch("meta.json", { cache: "no-store" });
    if (!res.ok) return null;
    const meta = await res.json();
    return (meta && typeof meta.build_id === "string") ? meta.build_id : null;
  } catch (_) {
    return null;
  }
}

async function init() {
  registerServiceWorker();

  let cachedData = readLocalCache();
  let cachedBuildId = null;
  try {
    cachedBuildId = localStorage.getItem(CACHE_BUILD_ID_KEY);
  } catch (_) {}

  if (cachedData) {
    try {
      appData = cachedData;
      render();
    } catch (renderErr) {
      console.warn("Discarding incompatible cached data:", renderErr);
      appData = null;
      cachedData = null;
      cachedBuildId = null;
      clearLocalCache();
    }
  }

  try {
    const remoteBuildId = await fetchRemoteBuildId();
    if (cachedData && remoteBuildId && remoteBuildId === cachedBuildId) {
      return;
    }

    const dataUrl = remoteBuildId
      ? `data.json?v=${encodeURIComponent(remoteBuildId)}`
      : `data.json?t=${Date.now()}`;
    const res = await fetch(dataUrl, { cache: "no-store" });
    if (!res.ok) throw new Error("Could not load data.json");
    const freshData = await res.json();
    appData = freshData;
    writeLocalCache(freshData, remoteBuildId || freshData.generated_at || "");
    render();
  } catch (err) {
    console.error(err);
    if (!appData) {
      document.getElementById("hero-headline").innerText = "Ready to Sync";
      document.getElementById("hero-summary").innerText = "Connect your Hevy API key to view your live recommendations.";
    }
  }
}

function render() {
  if (!appData) return;

  // 1. Last Updated
  document.getElementById("last-updated").innerText = `Updated: ${appData.generated_at}`;

  // 2. Hero Section
  const rec = appData.today_recommendation;
  document.getElementById("hero-headline").innerText = rec.headline;
  document.getElementById("hero-summary").innerText = rec.summary;

  const tagsContainer = document.getElementById("recommended-tags");
  tagsContainer.innerHTML = "";
  if (rec.focus_muscles && rec.focus_muscles.length > 0) {
    rec.focus_muscles.forEach(muscle => {
      const tag = document.createElement("span");
      tag.className = "tag-focus";
      tag.innerHTML = `✓ <strong>${muscle}</strong> (Ready & Priority)`;
      tagsContainer.appendChild(tag);
    });
  } else {
    tagsContainer.innerHTML = `<span class="tag-focus empty-tag">All muscle targets completed! Rest or active recovery.</span>`;
  }

  // 3. Muscle Grid
  renderMuscles();

  // 4. Recent Workouts
  const workoutList = document.getElementById("workout-list");
  workoutList.innerHTML = "";
  if (appData.recent_workouts && appData.recent_workouts.length > 0) {
    appData.recent_workouts.forEach(w => {
      const item = document.createElement("div");
      item.className = "workout-item";
      const timeLabel = w.hours_ago < 24 ? `${Math.round(w.hours_ago)}h ago` : `${Math.round(w.hours_ago / 24)}d ago`;
      item.innerHTML = `
        <div>
          <div class="workout-item-title">${w.title}</div>
          <div class="workout-item-date">${w.date} (${timeLabel})</div>
        </div>
        <div class="workout-item-sets">${w.total_sets} sets</div>
      `;
      workoutList.appendChild(item);
    });
  } else {
    workoutList.innerHTML = `<p class="empty-log-msg">No recent workouts logged.</p>`;
  }
}

function getPrimaryWindowDays() {
  return (appData && appData.primary_window_days) ? Number(appData.primary_window_days) : 7;
}

function getConfiguredWindows() {
  if (appData && Array.isArray(appData.windows_days) && appData.windows_days.length > 0) {
    return appData.windows_days.map(Number);
  }
  return [getPrimaryWindowDays()];
}

function resolveSelectedDays(windows, primaryDays) {
  const parsed = typeof currentWindow === "number" ? currentWindow : null;
  if (parsed !== null && windows.includes(parsed)) {
    return parsed;
  }
  return primaryDays;
}

function renderWindowToggles(windows, selectedDays) {
  const container = document.getElementById("window-toggles");
  if (!container) return;

  const existingBtns = Array.from(container.querySelectorAll("button.toggle-btn"));
  const sameButtons = existingBtns.length === windows.length &&
    existingBtns.every((btn, idx) => Number(btn.dataset.days) === windows[idx] && btn._boundWindowToggle);

  if (sameButtons) {
    existingBtns.forEach(btn => {
      const isSelected = Number(btn.dataset.days) === selectedDays;
      btn.classList.toggle("active", isSelected);
      btn.setAttribute("aria-pressed", String(isSelected));
    });
    return;
  }

  container.innerHTML = "";
  windows.forEach(days => {
    const isSelected = days === selectedDays;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `toggle-btn${isSelected ? " active" : ""}`;
    btn.dataset.days = String(days);
    btn.setAttribute("aria-pressed", String(isSelected));
    btn.textContent = `${days}d`;
    btn._boundWindowToggle = true;
    btn.addEventListener("click", () => {
      currentWindow = days;
      renderMuscles();
    });
    container.appendChild(btn);
  });
}

function getSetsForWindow(muscle, selectedDays, isPrimary) {
  const setsMap = (muscle && muscle.sets_by_days && typeof muscle.sets_by_days === "object")
    ? muscle.sets_by_days
    : null;
  const key = String(selectedDays);
  if (setsMap && Object.prototype.hasOwnProperty.call(setsMap, key)) {
    const val = Number(setsMap[key]);
    return Number.isFinite(val) ? val : 0;
  }
  if (isPrimary) {
    const fallback = Number(muscle && muscle.sets_7d);
    return Number.isFinite(fallback) ? fallback : 0;
  }
  return 0;
}

function evaluateMuscleForWindow(muscle, selectedDays, isPrimary) {
  const sets = getSetsForWindow(muscle, selectedDays, isPrimary);
  const rawTarget = Number(muscle && muscle.weekly_target);
  const target = Number.isFinite(rawTarget) && rawTarget >= 0 ? rawTarget : 0;
  const deficit = sets >= target ? 0 : Math.max(0, Math.round((target - sets) * 10) / 10);
  const rawPct = target > 0 ? Math.round((sets / target) * 100) : 100;
  const pct = Math.max(0, Math.min(100, rawPct));

  let status;
  if (deficit === 0) {
    status = "done";
  } else if (muscle && muscle.hours_since_last === null) {
    status = "ready";
  } else if (muscle && typeof muscle.hours_since_last === "number" && Number.isFinite(muscle.hours_since_last)) {
    const rawThreshold = Number(muscle.recovery_threshold_hours);
    const threshold = (Number.isFinite(rawThreshold) && rawThreshold > 0)
      ? rawThreshold
      : DEFAULT_RECOVERY_THRESHOLD_HOURS;
    if (muscle.hours_since_last >= threshold) {
      status = "ready";
    } else if (muscle.hours_since_last >= threshold / 2) {
      status = "recovering";
    } else {
      status = "resting";
    }
  } else if (
    muscle &&
    typeof muscle.recovery_status === "string" &&
    muscle.recovery_status !== "done" &&
    Object.prototype.hasOwnProperty.call(STATUS_PRIORITY, muscle.recovery_status)
  ) {
    status = muscle.recovery_status;
  } else {
    status = "ready";
  }

  return {
    muscle,
    sets,
    target,
    deficit,
    pct,
    status
  };
}

function sortEvaluatedMuscles(evaluatedList) {
  return evaluatedList.slice().sort((a, b) => {
    const prioA = Object.prototype.hasOwnProperty.call(STATUS_PRIORITY, a.status)
      ? STATUS_PRIORITY[a.status]
      : 99;
    const prioB = Object.prototype.hasOwnProperty.call(STATUS_PRIORITY, b.status)
      ? STATUS_PRIORITY[b.status]
      : 99;
    if (prioA !== prioB) return prioA - prioB;
    if (b.deficit !== a.deficit) return b.deficit - a.deficit;
    const nameA = String((a.muscle && a.muscle.name) || "");
    const nameB = String((b.muscle && b.muscle.name) || "");
    return nameA < nameB ? -1 : (nameA > nameB ? 1 : 0);
  });
}

function renderMuscles() {
  const grid = document.getElementById("muscle-grid");
  grid.innerHTML = "";

  const primaryDays = getPrimaryWindowDays();
  const windows = getConfiguredWindows();
  const selectedDays = resolveSelectedDays(windows, primaryDays);
  currentWindow = selectedDays;

  renderWindowToggles(windows, selectedDays);

  const isPrimary = selectedDays === primaryDays;

  // Evaluate and sort muscles dynamically for the active day window:
  // ready (by window deficit) -> recovering -> resting -> done
  const evaluatedMuscles = sortEvaluatedMuscles(
    appData.muscles.map(m => evaluateMuscleForWindow(m, selectedDays, isPrimary))
  );

  evaluatedMuscles.forEach(({ muscle: m, sets, target, pct, status }) => {
    const badgeLabel = status === "done" ? "✓ Done" : status;
    const card = document.createElement("div");

    if (isPrimary) {
      card.className = `muscle-card status-${status}`;
      card.innerHTML = `
        <div class="muscle-card-top">
          <span class="muscle-name">${m.name}</span>
          <span class="badge-status ${status}">${badgeLabel}</span>
        </div>
        <div class="muscle-rest-info">Last hit: ${m.rest_label}</div>
        <div class="progress-container">
          <div class="progress-label-row">
            <span class="sets-done">${sets} sets</span>
            <span class="sets-target">Goal: ${target} sets (${pct}%)</span>
          </div>
          <div class="progress-bar-bg">
            <div class="progress-bar-fill ${status}" style="width: ${pct}%"></div>
          </div>
        </div>
      `;
    } else {
      card.className = `muscle-card muscle-card-compact status-${status}`;
      card.innerHTML = `
        <div class="muscle-card-top">
          <span class="muscle-name">${m.name}</span>
          <span class="badge-status ${status}">${badgeLabel}</span>
        </div>
        <div class="muscle-card-compact-progress">
          <div class="progress-bar-bg progress-bar-compact">
            <div class="progress-bar-fill ${status}" style="width: ${pct}%"></div>
          </div>
          <span class="muscle-sets-numeric">
            <strong class="sets-count-val">${sets}</strong>
            <span class="sets-count-goal">/ ${target} sets</span>
          </span>
        </div>
      `;
    }

    grid.appendChild(card);
  });
}

document.addEventListener("DOMContentLoaded", init);
