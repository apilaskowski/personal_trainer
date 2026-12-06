let appData = null;
let currentWindow = "7d"; // "7d" or "14d"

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

function renderMuscles() {
  const grid = document.getElementById("muscle-grid");
  grid.innerHTML = "";

  const is7d = currentWindow === "7d";

  // Server delivers muscles pre-sorted by priority: ready (by deficit) -> recovering -> resting -> done
  appData.muscles.forEach(m => {
    const sets = is7d ? m.sets_7d : m.sets_14d;
    const target = is7d ? m.weekly_target : (m.weekly_target * 2);
    const pct = Math.min(100, Math.round((sets / target) * 100));

    const card = document.createElement("div");
    card.className = "muscle-card";

    const badgeLabel = m.recovery_status === "done" ? "✓ Done" : m.recovery_status;

    card.innerHTML = `
      <div class="muscle-card-top">
        <span class="muscle-name">${m.name}</span>
        <span class="badge-status ${m.recovery_status}">${badgeLabel}</span>
      </div>
      <div class="muscle-rest-info">Last hit: ${m.rest_label}</div>
      <div class="progress-container">
        <div class="progress-label-row">
          <span class="sets-done">${sets} sets</span>
          <span class="sets-target">Goal: ${target} sets (${pct}%)</span>
        </div>
        <div class="progress-bar-bg">
          <div class="progress-bar-fill ${m.recovery_status}" style="width: ${pct}%"></div>
        </div>
      </div>
    `;
    grid.appendChild(card);
  });
}

// Toggle handlers
document.getElementById("btn-7d").addEventListener("click", () => {
  currentWindow = "7d";
  document.getElementById("btn-7d").classList.add("active");
  document.getElementById("btn-14d").classList.remove("active");
  renderMuscles();
});

document.getElementById("btn-14d").addEventListener("click", () => {
  currentWindow = "14d";
  document.getElementById("btn-14d").classList.add("active");
  document.getElementById("btn-7d").classList.remove("active");
  renderMuscles();
});

document.addEventListener("DOMContentLoaded", init);
