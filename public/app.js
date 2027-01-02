let appData = null;
let currentWindow = null;
let currentBodyView = "front";
let programmaticScrollTarget = null;
let programmaticScrollTimer = null;
let isBodyTrackTouching = false;
let lastBodyTrackWidth = 0;
let activeModalMuscle = null;
let lastModalTriggerEl = null;
let latestEvaluatedMap = new Map();
let latestRenderNowMs = Date.now();
let latestElapsedHours = 0;
let lastRemoteCheckMs = 0;

const DEFAULT_RECOVERY_THRESHOLD_HOURS = 48;
const NEARLY_DONE_PROGRESS_RATIO = 0.70;
const STATUS_PRIORITY = {
  fresh: 0,
  recovering: 1,
  resting: 2
};

const CACHE_DATA_KEY = "pt_data_cache_v2";
const CACHE_BUILD_ID_KEY = "pt_build_id_v2";
const HEVY_WORKOUT_BASE_URL = "https://hevy.com/workout/";

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getHevyWorkoutUrl(workoutId) {
  if (!workoutId || typeof workoutId !== "string") return null;
  const trimmed = workoutId.trim();
  if (!trimmed || trimmed.startsWith("mock_")) return null;
  if (!/^[A-Za-z0-9_-]+$/.test(trimmed)) return null;
  return `${HEVY_WORKOUT_BASE_URL}${encodeURIComponent(trimmed)}`;
}

function formatRelativeHours(hoursAgo) {
  const hrs = Number(hoursAgo);
  if (!Number.isFinite(hrs) || hrs < 0) return "";
  return hrs < 24 ? `${Math.round(hrs)}h ago` : `${Math.round(hrs / 24)}d ago`;
}

function parseTimestampMs(value) {
  if (!value || typeof value !== "string") return NaN;
  const trimmed = value.trim();
  if (!trimmed) return NaN;
  const normalized = trimmed.endsWith(" UTC")
    ? `${trimmed.slice(0, -4).replace(" ", "T")}Z`
    : trimmed;
  return Date.parse(normalized);
}

function getElapsedHoursSinceBuild(data, nowMs = Date.now()) {
  if (!data || typeof data !== "object") return 0;
  const isoMs = parseTimestampMs(data.generated_at_iso);
  const buildMs = Number.isFinite(isoMs) ? isoMs : parseTimestampMs(data.generated_at);
  if (!Number.isFinite(buildMs)) return 0;
  return Math.max(0, (nowMs - buildMs) / 3600000);
}

function getLiveItemHoursAgo(item, nowMs = latestRenderNowMs, elapsedHours = latestElapsedHours) {
  if (!item || typeof item !== "object") return NaN;
  const startMs = parseTimestampMs(item.start_time);
  if (Number.isFinite(startMs)) {
    return Math.max(0, (nowMs - startMs) / 3600000);
  }
  const baseHrs = Number(item.hours_ago);
  if (Number.isFinite(baseHrs) && baseHrs >= 0) {
    return baseHrs + Math.max(0, elapsedHours);
  }
  return NaN;
}

function getLiveMuscleHoursSinceLast(muscle, nowMs = latestRenderNowMs, elapsedHours = latestElapsedHours) {
  if (!muscle || muscle.last_trained === null) return null;
  const trainedMs = parseTimestampMs(muscle.last_trained);
  if (Number.isFinite(trainedMs)) {
    return Math.max(0, Math.round(((nowMs - trainedMs) / 3600000) * 10) / 10);
  }
  const baseHrs = Number(muscle.hours_since_last);
  if (!Number.isFinite(baseHrs) || baseHrs >= 999) return null;
  return Math.round((baseHrs + Math.max(0, elapsedHours)) * 10) / 10;
}

function computeLiveRecommendation(data, evaluatedPrimaryMuscles, primaryDays, elapsedHours = 0) {
  if (elapsedHours <= 0 && data && data.today_recommendation) {
    return data.today_recommendation;
  }

  const freshIncomplete = evaluatedPrimaryMuscles
    .filter(e => e.recoveryStatus === "fresh" && !e.quotaDone && e.deficit > 0)
    .slice()
    .sort((a, b) => {
      if (b.deficit !== a.deficit) return b.deficit - a.deficit;
      return a.sets - b.sets;
    });

  const focusMuscles = freshIncomplete.slice(0, 4).map(e => e.muscle.name);
  if (focusMuscles.length > 0) {
    return {
      focus_muscles: focusMuscles,
      headline: `Today's Focus: ${focusMuscles.join(", ")}`,
      summary: `These muscles have had full required rest and are currently highest priority for your rolling ${primaryDays}-day volume goals.`
    };
  }

  const allDone = evaluatedPrimaryMuscles.length > 0 && evaluatedPrimaryMuscles.every(e => e.quotaDone);
  if (allDone) {
    return {
      focus_muscles: [],
      headline: "All Muscle Targets Completed! 🎉",
      summary: "You have hit your weekly set volume for all muscle groups. Focus on rest or light active recovery."
    };
  }

  return {
    focus_muscles: [],
    headline: "All Muscles Resting or Recovering",
    summary: "You have muscles needing volume, but they are currently resting or recovering. Take today for recovery."
  };
}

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

function clearProgrammaticScrollLock() {
  programmaticScrollTarget = null;
  if (programmaticScrollTimer) {
    clearTimeout(programmaticScrollTimer);
    programmaticScrollTimer = null;
  }
}

function scrollBodyTrackToView(viewKey, smooth = true) {
  const track = document.getElementById("body-map-track");
  if (!track) return;
  const width = track.clientWidth;
  if (width <= 0) return;
  lastBodyTrackWidth = width;
  const targetLeft = viewKey === "back" ? width : 0;
  if (Math.abs(track.scrollLeft - targetLeft) <= 1) {
    clearProgrammaticScrollLock();
    return;
  }

  const prefersReducedMotion =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const useSmooth = Boolean(smooth && !prefersReducedMotion);

  if (useSmooth) {
    programmaticScrollTarget = viewKey;
    if (programmaticScrollTimer) clearTimeout(programmaticScrollTimer);
    programmaticScrollTimer = setTimeout(() => {
      programmaticScrollTarget = null;
      programmaticScrollTimer = null;
    }, 450);
  } else {
    clearProgrammaticScrollLock();
  }

  if (typeof track.scrollTo === "function") {
    try {
      track.scrollTo({ left: targetLeft, behavior: useSmooth ? "smooth" : "auto" });
      return;
    } catch (_) {
      // Fallback for environments without ScrollToOptions support
    }
  }
  clearProgrammaticScrollLock();
  track.scrollLeft = targetLeft;
}

function syncBodySlideAccessibility() {
  const track = document.getElementById("body-map-track");
  if (!track) return;
  const slides = Array.from(track.querySelectorAll(".body-map-slide[data-view]"));
  slides.forEach(slide => {
    const isActive = slide.dataset.view === currentBodyView;
    if (!isActive && document.activeElement && slide.contains(document.activeElement)) {
      if (typeof document.activeElement.blur === "function") {
        document.activeElement.blur();
      }
    }
    slide.setAttribute("aria-hidden", String(!isActive));
    const groups = slide.querySelectorAll(".body-muscle-group");
    groups.forEach(g => {
      g.setAttribute("tabindex", isActive ? "0" : "-1");
    });
  });
}

function setBodyView(nextView, options = {}) {
  const resolved = nextView === "back" ? "back" : "front";
  const shouldScroll = options.scroll !== false;
  const smooth = options.smooth !== false;
  currentBodyView = resolved;
  updateBodyViewButtons();
  syncBodySlideAccessibility();
  if (shouldScroll) {
    scrollBodyTrackToView(resolved, smooth);
  }
}

function bindBodyViewToggles() {
  const container = document.getElementById("body-view-toggles");
  if (!container || container._boundBodyToggles) return;
  container._boundBodyToggles = true;

  const buttons = Array.from(container.querySelectorAll("button.toggle-btn[data-view]"));
  buttons.forEach(btn => {
    btn.addEventListener("click", () => {
      const nextView = btn.dataset.view === "back" ? "back" : "front";
      setBodyView(nextView, { scroll: true, smooth: true });
    });
  });

  container.addEventListener("keydown", evt => {
    if (evt.key === "ArrowLeft" || evt.key === "ArrowRight") {
      evt.preventDefault();
      const nextView = evt.key === "ArrowRight" ? "back" : "front";
      setBodyView(nextView, { scroll: true, smooth: true });
      const targetBtn = container.querySelector(`button.toggle-btn[data-view="${nextView}"]`);
      if (targetBtn) targetBtn.focus();
    }
  });
}

function updateBodyViewButtons() {
  const container = document.getElementById("body-view-toggles");
  if (container) {
    const buttons = Array.from(container.querySelectorAll("button.toggle-btn[data-view]"));
    buttons.forEach(btn => {
      const isActive = btn.dataset.view === currentBodyView;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-pressed", String(isActive));
    });
  }

  const dotsContainer = document.getElementById("body-map-dots");
  if (dotsContainer) {
    const dots = Array.from(dotsContainer.querySelectorAll(".body-map-dot[data-view]"));
    dots.forEach(dot => {
      dot.classList.toggle("active", dot.dataset.view === currentBodyView);
    });
  }
}

function bindBodyMapCarousel(stage, track) {
  if (!track) return;

  if (!track._boundBodyCarousel) {
    track._boundBodyCarousel = true;

    track.addEventListener("touchstart", () => {
      isBodyTrackTouching = true;
      clearProgrammaticScrollLock();
    }, { passive: true });

    const releaseTouch = evt => {
      if (evt && evt.touches && evt.touches.length > 0) return;
      isBodyTrackTouching = false;
    };
    track.addEventListener("touchend", releaseTouch, { passive: true });
    track.addEventListener("touchcancel", releaseTouch, { passive: true });
    track.addEventListener("pointerdown", clearProgrammaticScrollLock, { passive: true });
    track.addEventListener("wheel", clearProgrammaticScrollLock, { passive: true });

    track.addEventListener("scroll", () => {
      const width = track.clientWidth;
      if (width <= 0) return;
      if (lastBodyTrackWidth > 0 && width !== lastBodyTrackWidth) {
        lastBodyTrackWidth = width;
        if (!isBodyTrackTouching) {
          scrollBodyTrackToView(currentBodyView, false);
        }
        return;
      }
      lastBodyTrackWidth = width;
      if (programmaticScrollTarget) {
        const targetLeft = programmaticScrollTarget === "back" ? width : 0;
        if (Math.abs(track.scrollLeft - targetLeft) <= 2) {
          clearProgrammaticScrollLock();
        }
        return;
      }
      const nextView = track.scrollLeft >= width * 0.5 ? "back" : "front";
      if (nextView !== currentBodyView) {
        setBodyView(nextView, { scroll: false });
      }
    }, { passive: true });
  }

  if (stage) {
    const dotsContainer = stage.querySelector("#body-map-dots");
    if (dotsContainer && !dotsContainer._boundBodyDots) {
      dotsContainer._boundBodyDots = true;
      Array.from(dotsContainer.querySelectorAll(".body-map-dot[data-view]")).forEach(dot => {
        dot.addEventListener("click", () => {
          const nextView = dot.dataset.view === "back" ? "back" : "front";
          setBodyView(nextView, { scroll: true, smooth: true });
        });
      });
    }
  }

  if (!window._boundBodyTrackResize) {
    window._boundBodyTrackResize = true;
    window.addEventListener("resize", () => {
      const activeTrack = document.getElementById("body-map-track");
      const width = activeTrack ? activeTrack.clientWidth : 0;
      if (width > 0 && width !== lastBodyTrackWidth) {
        lastBodyTrackWidth = width;
        if (!isBodyTrackTouching) {
          scrollBodyTrackToView(currentBodyView, false);
        }
      }
    });
  }
}

function ensureBodyMapCarousel(stage) {
  if (!stage) return null;
  let track = stage.querySelector("#body-map-track");
  if (!track) {
    stage.innerHTML = `
      <div class="body-map-track" id="body-map-track">
        <div class="body-map-slide" data-view="front"></div>
        <div class="body-map-slide" data-view="back"></div>
      </div>
      <div class="body-map-dots" id="body-map-dots" aria-hidden="true">
        <span class="body-map-dot active" data-view="front"></span>
        <span class="body-map-dot" data-view="back"></span>
      </div>
    `;
    track = stage.querySelector("#body-map-track");
  }
  bindBodyMapCarousel(stage, track);
  const frontSlide = track.querySelector('.body-map-slide[data-view="front"]');
  const backSlide = track.querySelector('.body-map-slide[data-view="back"]');
  return { track, frontSlide, backSlide };
}

function bindModalEvents() {
  const overlay = document.getElementById("muscle-modal-overlay");
  const closeBtn = document.getElementById("modal-close-btn");
  if (!overlay || overlay._boundModal) return;
  overlay._boundModal = true;

  if (closeBtn) {
    closeBtn.addEventListener("click", closeMuscleModal);
  }

  overlay.addEventListener("click", evt => {
    if (evt.target === overlay) {
      closeMuscleModal();
    }
  });

  document.addEventListener("keydown", evt => {
    if (!activeModalMuscle) return;
    if (evt.key === "Escape") {
      evt.preventDefault();
      closeMuscleModal();
      return;
    }
    if (evt.key === "Tab") {
      const sheet = overlay.querySelector(".modal-sheet");
      if (!sheet) return;
      const focusable = Array.from(
        sheet.querySelectorAll('button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])')
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (evt.shiftKey && document.activeElement === first) {
        evt.preventDefault();
        last.focus();
      } else if (!evt.shiftKey && document.activeElement === last) {
        evt.preventDefault();
        first.focus();
      }
    }
  });
}

async function refreshFromRemoteIfUpdated() {
  lastRemoteCheckMs = Date.now();
  const remoteBuildId = await fetchRemoteBuildId();
  let cachedBuildId = null;
  try {
    cachedBuildId = localStorage.getItem(CACHE_BUILD_ID_KEY);
  } catch (_) {}

  if (appData && remoteBuildId && remoteBuildId === cachedBuildId) {
    return false;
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
  return true;
}

function bindVisibilityRefresh() {
  if (document._boundVisibilityRefresh) return;
  document._boundVisibilityRefresh = true;

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible") return;
    if (appData) {
      render();
    }
    if (Date.now() - lastRemoteCheckMs > 30000) {
      refreshFromRemoteIfUpdated().catch(() => {});
    }
  });

  // Keep always-open desktop/tablet tabs advancing recovery clocks & window cutoffs live
  // without detaching active modal triggers or dropping active keyboard (:focus-visible) focus.
  setInterval(() => {
    if (document.visibilityState !== "visible" || !appData || activeModalMuscle || isBodyTrackTouching) return;
    const activeEl = document.activeElement;
    let hasKeyboardFocus = false;
    if (
      activeEl &&
      activeEl !== document.body &&
      activeEl !== document.documentElement &&
      typeof activeEl.closest === "function" &&
      activeEl.closest(".app-container") &&
      typeof activeEl.matches === "function"
    ) {
      try {
        hasKeyboardFocus = activeEl.matches(":focus-visible");
      } catch (_) {
        hasKeyboardFocus = false;
      }
    }
    if (!hasKeyboardFocus) {
      render();
    }
  }, 60000);
}

async function init() {
  registerServiceWorker();
  bindBodyViewToggles();
  bindModalEvents();
  bindVisibilityRefresh();

  let cachedData = readLocalCache();
  if (cachedData) {
    try {
      appData = cachedData;
      render();
    } catch (renderErr) {
      console.warn("Discarding incompatible cached data:", renderErr);
      appData = null;
      cachedData = null;
      clearLocalCache();
    }
  }

  try {
    await refreshFromRemoteIfUpdated();
  } catch (err) {
    console.error(err);
    if (!appData) {
      document.getElementById("hero-headline").innerText = "Ready to Sync";
      document.getElementById("hero-summary").innerText = "Connect your Hevy API key to view your live recommendations.";
    }
  }
}

function bindInteractiveActivation(el, handler) {
  el.addEventListener("click", handler);
  el.addEventListener("keydown", evt => {
    if (evt.key === "Enter" || evt.key === " ") {
      evt.preventDefault();
      handler();
    }
  });
}

function render() {
  if (!appData) return;

  const nowMs = Date.now();
  const elapsedHours = getElapsedHoursSinceBuild(appData, nowMs);
  latestRenderNowMs = nowMs;
  latestElapsedHours = elapsedHours;

  // 1. Last Updated (with live relative sync age when time has passed)
  const syncAge = elapsedHours >= 0.5 ? ` (${formatRelativeHours(elapsedHours)})` : "";
  document.getElementById("last-updated").innerText = `Last sync: ${appData.generated_at}${syncAge}`;

  // 2. Hero Section (recomputed live from primary window recovery & deficits)
  const primaryDays = getPrimaryWindowDays();
  const evaluatedPrimary = appData.muscles.map(m =>
    evaluateMuscleForWindow(m, primaryDays, true, nowMs, elapsedHours)
  );
  const rec = computeLiveRecommendation(appData, evaluatedPrimary, primaryDays, elapsedHours);
  document.getElementById("hero-headline").innerText = rec.headline;
  document.getElementById("hero-summary").innerText = rec.summary;

  const tagsContainer = document.getElementById("recommended-tags");
  tagsContainer.innerHTML = "";
  if (rec.focus_muscles && rec.focus_muscles.length > 0) {
    rec.focus_muscles.forEach(muscle => {
      const tag = document.createElement("span");
      tag.className = "tag-focus tag-focus-clickable";
      tag.setAttribute("role", "button");
      tag.setAttribute("tabindex", "0");
      tag.innerHTML = `● <strong>${escapeHtml(muscle)}</strong> (Fresh • Priority)`;
      bindInteractiveActivation(tag, () => openMuscleModal(muscle));
      tagsContainer.appendChild(tag);
    });
  } else {
    const emptyMsg = (rec.headline && rec.headline.startsWith("All Muscle Targets"))
      ? "All muscle targets completed! Rest or active recovery."
      : "Recovery day — muscles needing volume are still resting or recovering.";
    tagsContainer.innerHTML = `<span class="tag-focus empty-tag">${emptyMsg}</span>`;
  }

  // 3. Muscle Map & Muscle Grid
  renderMuscles(nowMs, elapsedHours);

  // 4. Recent Workouts (clickable Hevy links when workout ID is present)
  const workoutList = document.getElementById("workout-list");
  workoutList.innerHTML = "";
  if (appData.recent_workouts && appData.recent_workouts.length > 0) {
    appData.recent_workouts.forEach(w => {
      const hevyUrl = getHevyWorkoutUrl(w.id);
      const item = document.createElement(hevyUrl ? "a" : "div");
      item.className = hevyUrl ? "workout-item workout-item-link" : "workout-item";
      if (hevyUrl) {
        item.href = hevyUrl;
        item.target = "_blank";
        item.rel = "noopener noreferrer";
        item.setAttribute("aria-label", `Open ${w.title || "workout"} in Hevy`);
      }

      const liveWorkoutHrs = getLiveItemHoursAgo(w, nowMs, elapsedHours);
      const timeLabel = formatRelativeHours(liveWorkoutHrs);
      const dateDisplay = timeLabel ? `${escapeHtml(w.date)} (${escapeHtml(timeLabel)})` : escapeHtml(w.date);
      const arrowMarkup = hevyUrl ? `<span class="workout-ext-arrow" aria-hidden="true">↗</span>` : "";

      item.innerHTML = `
        <div>
          <div class="workout-item-title">${escapeHtml(w.title)}${arrowMarkup}</div>
          <div class="workout-item-date">${dateDisplay}</div>
        </div>
        <div class="workout-item-sets">${escapeHtml(w.total_sets)} sets</div>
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

function getSetsForWindow(muscle, selectedDays, isPrimary, nowMs = latestRenderNowMs, elapsedHours = latestElapsedHours) {
  if (
    elapsedHours > 0 &&
    muscle &&
    Array.isArray(muscle.recent_exercises) &&
    muscle.recent_exercises.length > 0
  ) {
    const cutoffHours = Number(selectedDays) * 24;
    let total = 0;
    muscle.recent_exercises.forEach(ex => {
      const hrs = getLiveItemHoursAgo(ex, nowMs, elapsedHours);
      if (Number.isFinite(hrs) && hrs <= cutoffHours) {
        const credited = Number(ex.credited_sets ?? ex.working_sets ?? 0);
        if (Number.isFinite(credited) && credited > 0) {
          total += credited;
        }
      }
    });
    const rounded = Math.round(total * 10) / 10;
    return rounded % 1 === 0 ? Math.trunc(rounded) : rounded;
  }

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

function formatSorenessLabel(recoveryStatus) {
  if (recoveryStatus === "recovering") return "Recovering";
  if (recoveryStatus === "resting") return "Resting";
  return "Fresh";
}

function buildProgressFillClass(recoveryStatus, volumeTier, quotaDone, sets) {
  const soreness = recoveryStatus || "fresh";
  const tier = volumeTier || (quotaDone ? "done" : "priority");
  const hasProgress = Number(sets) > 0 ? " has-progress" : "";
  const done = quotaDone ? " quota-done" : "";
  return `progress-bar-fill soreness-${soreness} tier-${tier}${hasProgress}${done}`;
}

function formatProgressLabels(entry, includePercent = false) {
  const {
    sets,
    target,
    deficit,
    extraSets = 0,
    rawPct = entry.pct,
    quotaDone
  } = entry;
  const setsPrefix = quotaDone ? "✓ " : "";
  const setsDoneLabel = `${setsPrefix}${escapeHtml(sets)} / ${escapeHtml(target)} sets`;

  let targetStatusLabel;
  if (quotaDone) {
    const extraPart = extraSets > 0 ? `+${escapeHtml(extraSets)}` : "";
    const pctPart = includePercent ? `${escapeHtml(rawPct)}%` : "";
    if (extraPart && pctPart) {
      targetStatusLabel = `Goal Met (${extraPart} · ${pctPart})`;
    } else if (extraPart || pctPart) {
      targetStatusLabel = `Goal Met (${extraPart || pctPart})`;
    } else {
      targetStatusLabel = "Goal Met";
    }
  } else {
    const pctSuffix = includePercent ? ` (${escapeHtml(rawPct)}%)` : "";
    targetStatusLabel = `${escapeHtml(deficit)} left${pctSuffix}`;
  }

  return { setsDoneLabel, targetStatusLabel };
}

function evaluateMuscleForWindow(
  muscle,
  selectedDays,
  isPrimary,
  nowMs = latestRenderNowMs,
  elapsedHours = latestElapsedHours
) {
  const sets = getSetsForWindow(muscle, selectedDays, isPrimary, nowMs, elapsedHours);
  const rawTarget = Number(muscle && muscle.weekly_target);
  const target = Number.isFinite(rawTarget) && rawTarget >= 0 ? rawTarget : 0;
  const deficit = sets >= target ? 0 : Math.max(0, Math.round((target - sets) * 10) / 10);
  const extraSets = sets > target ? Math.max(0, Math.round((sets - target) * 10) / 10) : 0;
  const rawPct = target > 0 ? Math.round((sets / target) * 100) : 100;
  const pct = Math.max(0, Math.min(100, rawPct));

  // Axis 2: Weekly volume quota completion & Body Map shade tier
  const quotaDone = deficit === 0;
  let volumeTier;
  if (quotaDone) {
    volumeTier = "done";
  } else if (target > 0 && (sets / target) >= NEARLY_DONE_PROGRESS_RATIO) {
    volumeTier = "nearly_done";
  } else {
    volumeTier = "priority";
  }

  // Axis 1: Pure biological soreness / recovery computed live from last_trained timestamp
  const hoursSinceLast = getLiveMuscleHoursSinceLast(muscle, nowMs, elapsedHours);
  let recoveryStatus;
  if (!muscle || muscle.last_trained === null || (hoursSinceLast === null && muscle.hours_since_last === null)) {
    recoveryStatus = "fresh";
  } else if (typeof hoursSinceLast === "number" && Number.isFinite(hoursSinceLast)) {
    const rawThreshold = Number(muscle.recovery_threshold_hours);
    const threshold = (Number.isFinite(rawThreshold) && rawThreshold > 0)
      ? rawThreshold
      : DEFAULT_RECOVERY_THRESHOLD_HOURS;
    if (hoursSinceLast >= threshold) {
      recoveryStatus = "fresh";
    } else if (hoursSinceLast >= threshold / 2) {
      recoveryStatus = "recovering";
    } else {
      recoveryStatus = "resting";
    }
  } else if (
    typeof muscle.recovery_status === "string" &&
    (muscle.recovery_status === "recovering" || muscle.recovery_status === "resting")
  ) {
    recoveryStatus = muscle.recovery_status;
  } else {
    recoveryStatus = "fresh";
  }

  return {
    muscle,
    sets,
    target,
    deficit,
    extraSets,
    rawPct,
    pct,
    hoursSinceLast,
    recoveryStatus,
    quotaDone,
    volumeTier
  };
}

function sortEvaluatedMuscles(evaluatedList) {
  return evaluatedList.slice().sort((a, b) => {
    const doneGroupA = a.quotaDone ? 1 : 0;
    const doneGroupB = b.quotaDone ? 1 : 0;
    if (doneGroupA !== doneGroupB) return doneGroupA - doneGroupB;

    const prioA = Object.prototype.hasOwnProperty.call(STATUS_PRIORITY, a.recoveryStatus)
      ? STATUS_PRIORITY[a.recoveryStatus]
      : 99;
    const prioB = Object.prototype.hasOwnProperty.call(STATUS_PRIORITY, b.recoveryStatus)
      ? STATUS_PRIORITY[b.recoveryStatus]
      : 99;
    if (prioA !== prioB) return prioA - prioB;
    if (b.deficit !== a.deficit) return b.deficit - a.deficit;
    const nameA = String((a.muscle && a.muscle.name) || "");
    const nameB = String((b.muscle && b.muscle.name) || "");
    return nameA < nameB ? -1 : (nameA > nameB ? 1 : 0);
  });
}

function renderBodyMapSection() {
  const stage = document.getElementById("body-map-stage");
  if (!stage || !window.BodyMap || typeof window.BodyMap.renderBodyMap !== "function") return;
  const carousel = ensureBodyMapCarousel(stage);
  if (!carousel || !carousel.frontSlide || !carousel.backSlide) return;

  window.BodyMap.renderBodyMap(carousel.frontSlide, "front", latestEvaluatedMap, openMuscleModal);
  window.BodyMap.renderBodyMap(carousel.backSlide, "back", latestEvaluatedMap, openMuscleModal);

  updateBodyViewButtons();
  syncBodySlideAccessibility();
  if (!programmaticScrollTarget && !isBodyTrackTouching) {
    scrollBodyTrackToView(currentBodyView, false);
  }
}

function getExercisesForWindow(muscle, selectedDays, nowMs = latestRenderNowMs, elapsedHours = latestElapsedHours) {
  if (!muscle || !Array.isArray(muscle.recent_exercises)) return [];
  const targetDay = Number(selectedDays);
  const cutoffHours = targetDay * 24;
  return muscle.recent_exercises.filter(ex => {
    if (!ex || typeof ex !== "object") return false;
    if (elapsedHours <= 0 && Array.isArray(ex.windows_days)) {
      return ex.windows_days.map(Number).includes(targetDay);
    }
    const hrs = getLiveItemHoursAgo(ex, nowMs, elapsedHours);
    return Number.isFinite(hrs) && hrs <= cutoffHours;
  });
}

function formatRestLabelForWindow(
  muscle,
  recoveryStatus,
  selectedDays,
  isPrimary,
  hoursSinceLast = null,
  elapsedHours = latestElapsedHours
) {
  if (
    isPrimary &&
    elapsedHours <= 0 &&
    muscle &&
    typeof muscle.rest_label === "string" &&
    muscle.rest_label &&
    !muscle.rest_label.startsWith("Target Met")
  ) {
    return muscle.rest_label;
  }

  const rawHrs = (typeof hoursSinceLast === "number" && Number.isFinite(hoursSinceLast))
    ? hoursSinceLast
    : (muscle ? muscle.hours_since_last : null);
  const hrs = typeof rawHrs === "number" && Number.isFinite(rawHrs) ? rawHrs : null;
  const neverTrained = !muscle || muscle.last_trained === null || hrs === null || hrs >= 999;

  if (neverTrained) {
    return `Rested (> ${selectedDays} days)`;
  }

  if (recoveryStatus === "fresh") {
    const days = (hrs / 24).toFixed(1);
    return `${days}d ago (${Math.trunc(hrs)}h)`;
  }
  if (recoveryStatus === "recovering") {
    return `${Math.trunc(hrs)}h ago (Recovering)`;
  }
  return `${Math.trunc(hrs)}h ago (Resting)`;
}

function openMuscleModal(muscleName) {
  if (!muscleName || !latestEvaluatedMap.has(muscleName)) return;
  const wasOpen = Boolean(activeModalMuscle);
  if (!wasOpen) {
    lastModalTriggerEl = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  }
  activeModalMuscle = muscleName;
  renderMuscleModal();

  const overlay = document.getElementById("muscle-modal-overlay");
  if (overlay) {
    overlay.hidden = false;
    overlay.setAttribute("aria-hidden", "false");
    document.body.classList.add("modal-open");
  }

  if (!wasOpen) {
    const closeBtn = document.getElementById("modal-close-btn");
    if (closeBtn) {
      closeBtn.focus();
    }
  }
}

function closeMuscleModal() {
  activeModalMuscle = null;
  const overlay = document.getElementById("muscle-modal-overlay");
  if (overlay) {
    overlay.hidden = true;
    overlay.setAttribute("aria-hidden", "true");
  }
  document.body.classList.remove("modal-open");

  if (lastModalTriggerEl && document.contains(lastModalTriggerEl)) {
    lastModalTriggerEl.focus();
  }
  lastModalTriggerEl = null;
}

function renderMuscleModal() {
  if (!activeModalMuscle || !latestEvaluatedMap.has(activeModalMuscle)) return;
  const entry = latestEvaluatedMap.get(activeModalMuscle);
  const { muscle: m, sets, pct, hoursSinceLast, recoveryStatus, quotaDone, volumeTier } = entry;
  const primaryDays = getPrimaryWindowDays();
  const selectedDays = currentWindow || primaryDays;
  const isPrimary = selectedDays === primaryDays;

  const nameEl = document.getElementById("modal-muscle-name");
  const badgeEl = document.getElementById("modal-muscle-badge");
  const quotaBadgeEl = document.getElementById("modal-muscle-quota-badge");
  const metaEl = document.getElementById("modal-muscle-meta");
  const progressEl = document.getElementById("modal-muscle-progress");
  const headingEl = document.getElementById("modal-exercises-heading");
  const listEl = document.getElementById("modal-exercise-list");

  if (!nameEl || !badgeEl || !metaEl || !progressEl || !headingEl || !listEl) return;

  nameEl.textContent = m.name;
  badgeEl.className = `badge-status ${recoveryStatus}`;
  badgeEl.textContent = formatSorenessLabel(recoveryStatus);
  if (quotaBadgeEl) {
    quotaBadgeEl.hidden = !quotaDone;
  }

  const threshold = Number(m.recovery_threshold_hours) || DEFAULT_RECOVERY_THRESHOLD_HOURS;
  const restLabel = formatRestLabelForWindow(
    m,
    recoveryStatus,
    selectedDays,
    isPrimary,
    hoursSinceLast,
    latestElapsedHours
  );
  metaEl.textContent = `Last hit: ${restLabel} • ${threshold}h recovery window`;

  const { setsDoneLabel, targetStatusLabel } = formatProgressLabels(entry, true);
  const modalFillClass = buildProgressFillClass(recoveryStatus, volumeTier, quotaDone, sets);
  const modalTrackClass = `progress-bar-bg${quotaDone ? " quota-done" : ""}`;

  progressEl.className = `modal-progress soreness-${recoveryStatus} tier-${volumeTier}${quotaDone ? " quota-done" : ""}`;
  progressEl.innerHTML = `
    <div class="progress-container">
      <div class="progress-label-row">
        <span class="sets-done">${setsDoneLabel}</span>
        <span class="sets-target">${targetStatusLabel}</span>
      </div>
      <div class="${modalTrackClass}">
        <div class="${modalFillClass}" style="width: ${pct}%"></div>
      </div>
    </div>
  `;

  headingEl.textContent = `Exercises Done (Last ${selectedDays}d)`;
  listEl.innerHTML = "";

  const exercises = getExercisesForWindow(m, selectedDays, latestRenderNowMs, latestElapsedHours);
  if (exercises.length === 0) {
    listEl.innerHTML = `<p class="empty-log-msg">No exercises logged for ${escapeHtml(m.name)} in the last ${escapeHtml(selectedDays)} days.</p>`;
    return;
  }

  exercises.forEach(ex => {
    const hevyUrl = getHevyWorkoutUrl(ex.workout_id);
    const row = document.createElement(hevyUrl ? "a" : "div");
    row.className = hevyUrl ? "modal-exercise-item modal-exercise-link" : "modal-exercise-item";
    if (hevyUrl) {
      row.href = hevyUrl;
      row.target = "_blank";
      row.rel = "noopener noreferrer";
      row.setAttribute("aria-label", `Open ${ex.exercise_title || "exercise"} workout in Hevy`);
    }

    const liveExHrs = getLiveItemHoursAgo(ex, latestRenderNowMs, latestElapsedHours);
    const relTime = formatRelativeHours(liveExHrs);
    const dateText = relTime ? `${escapeHtml(ex.date)} (${escapeHtml(relTime)})` : escapeHtml(ex.date);
    const arrowMarkup = hevyUrl ? `<span class="workout-ext-arrow" aria-hidden="true">↗</span>` : "";

    const credited = ex.credited_sets ?? ex.working_sets ?? 0;
    const rawSets = ex.working_sets ?? credited;
    const isSecondary = ex.role === "secondary";
    const setsLabel = `${credited} ${Number(credited) === 1 ? "set" : "sets"}`;
    const roleSubLabel = isSecondary
      ? `<span class="modal-exercise-role">${escapeHtml(rawSets)} secondary (0.5×)</span>`
      : "";

    row.innerHTML = `
      <div>
        <div class="modal-exercise-name">${escapeHtml(ex.exercise_title)}${arrowMarkup}</div>
        <div class="modal-exercise-date">${dateText}</div>
      </div>
      <div class="modal-exercise-sets-col">
        <span class="modal-exercise-sets">${escapeHtml(setsLabel)}</span>
        ${roleSubLabel}
      </div>
    `;
    listEl.appendChild(row);
  });
}

function renderMuscles(nowMs = null, elapsedHours = null) {
  const grid = document.getElementById("muscle-grid");
  grid.innerHTML = "";

  const effectiveNowMs = Number.isFinite(nowMs) ? nowMs : Date.now();
  const effectiveElapsed = Number.isFinite(elapsedHours)
    ? elapsedHours
    : getElapsedHoursSinceBuild(appData, effectiveNowMs);
  latestRenderNowMs = effectiveNowMs;
  latestElapsedHours = effectiveElapsed;

  const primaryDays = getPrimaryWindowDays();
  const windows = getConfiguredWindows();
  const selectedDays = resolveSelectedDays(windows, primaryDays);
  currentWindow = selectedDays;

  renderWindowToggles(windows, selectedDays);

  const isPrimary = selectedDays === primaryDays;

  // Evaluate and sort muscles dynamically for the active day window:
  // incomplete quota first (fresh by deficit -> recovering -> resting), then completed quota (quotaDone)
  const evaluatedMuscles = sortEvaluatedMuscles(
    appData.muscles.map(m =>
      evaluateMuscleForWindow(m, selectedDays, isPrimary, effectiveNowMs, effectiveElapsed)
    )
  );

  latestEvaluatedMap = new Map(
    evaluatedMuscles.map(item => [item.muscle.name, item])
  );

  renderBodyMapSection();
  if (activeModalMuscle) {
    renderMuscleModal();
  }

  evaluatedMuscles.forEach(entry => {
    const { muscle: m, sets, target, pct, hoursSinceLast, recoveryStatus, quotaDone, volumeTier } = entry;
    const badgeLabel = formatSorenessLabel(recoveryStatus);
    const restLabel = formatRestLabelForWindow(
      m,
      recoveryStatus,
      selectedDays,
      isPrimary,
      hoursSinceLast,
      effectiveElapsed
    );
    const setsPrefix = quotaDone ? "✓ " : "";
    const { setsDoneLabel, targetStatusLabel } = formatProgressLabels(entry, false);
    const fillClass = buildProgressFillClass(recoveryStatus, volumeTier, quotaDone, sets);
    const trackDoneClass = quotaDone ? " quota-done" : "";
    const cardStateClasses = `soreness-${recoveryStatus} tier-${volumeTier}${quotaDone ? " quota-done" : ""}`;

    const card = document.createElement("div");
    card.setAttribute("role", "button");
    card.setAttribute("tabindex", "0");
    card.setAttribute("aria-label", `View exercises for ${m.name}`);

    if (isPrimary) {
      card.className = `muscle-card ${cardStateClasses}`;
      card.innerHTML = `
        <div class="muscle-card-top">
          <span class="muscle-name">${escapeHtml(m.name)}</span>
          <span class="badge-status ${recoveryStatus}">${badgeLabel}</span>
        </div>
        <div class="muscle-rest-info">Last hit: ${escapeHtml(restLabel)}</div>
        <div class="progress-container">
          <div class="progress-label-row">
            <span class="sets-done">${setsDoneLabel}</span>
            <span class="sets-target">${targetStatusLabel}</span>
          </div>
          <div class="progress-bar-bg${trackDoneClass}">
            <div class="${fillClass}" style="width: ${pct}%"></div>
          </div>
        </div>
      `;
    } else {
      card.className = `muscle-card muscle-card-compact ${cardStateClasses}`;
      card.innerHTML = `
        <div class="muscle-card-top">
          <span class="muscle-name">${escapeHtml(m.name)}</span>
          <span class="badge-status ${recoveryStatus}">${badgeLabel}</span>
        </div>
        <div class="muscle-card-compact-progress">
          <div class="progress-bar-bg progress-bar-compact${trackDoneClass}">
            <div class="${fillClass}" style="width: ${pct}%"></div>
          </div>
          <span class="muscle-sets-numeric">
            <strong class="sets-count-val">${setsPrefix}${escapeHtml(sets)}</strong>
            <span class="sets-count-goal">/ ${escapeHtml(target)} sets</span>
          </span>
        </div>
      `;
    }

    bindInteractiveActivation(card, () => openMuscleModal(m.name));
    grid.appendChild(card);
  });
}

document.addEventListener("DOMContentLoaded", init);
