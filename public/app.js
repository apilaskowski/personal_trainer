let appData = null;
let currentWindow = "7d"; // "7d" or "14d"

async function init() {
  try {
    const res = await fetch(`data.json?t=${Date.now()}`);
    if (!res.ok) throw new Error("Could not load data.json");
    appData = await res.json();
    render();
  } catch (err) {
    console.error(err);
    document.getElementById("hero-headline").innerText = "Ready to Sync";
    document.getElementById("hero-summary").innerText = "Connect your Hevy API key to view your live recommendations.";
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

function renderMuscles() {
  const grid = document.getElementById("muscle-grid");
  grid.innerHTML = "";

  const primaryDays = getPrimaryWindowDays();
  const windows = getConfiguredWindows();
  const selectedDays = resolveSelectedDays(windows, primaryDays);
  currentWindow = selectedDays;

  renderWindowToggles(windows, selectedDays);

  const isPrimary = selectedDays === primaryDays;

  // Server delivers muscles pre-sorted by priority: ready (by deficit) -> recovering -> resting -> done
  appData.muscles.forEach(m => {
    const setsMap = m.sets_by_days || {};
    const sets = Object.prototype.hasOwnProperty.call(setsMap, String(selectedDays))
      ? setsMap[String(selectedDays)]
      : (isPrimary ? (m.sets_7d ?? 0) : 0);
    const target = m.weekly_target;

    const card = document.createElement("div");

    if (isPrimary) {
      const pct = target > 0 ? Math.min(100, Math.round((sets / target) * 100)) : 100;
      const badgeLabel = m.recovery_status === "done" ? "✓ Done" : m.recovery_status;

      card.className = "muscle-card";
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
    } else {
      card.className = "muscle-card muscle-card-compact";
      card.innerHTML = `
        <div class="muscle-card-compact-row">
          <span class="muscle-name">${m.name}</span>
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
