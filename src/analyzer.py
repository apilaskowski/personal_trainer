"""
Workout Analysis and Recommendation Engine for Personal Trainer.
Computes:
- Per-muscle recovery states based on physiological recovery thresholds.
- Configurable day-indexed rolling working set volumes (default: 7d, 6d, 5d) vs. weekly targets.
- Prioritized 'What to Train Today' focus recommendations.
"""

from datetime import datetime, timezone
from typing import TypedDict, Literal

from src.config import (
    DEFAULT_WEEKLY_GOALS,
    DEFAULT_RECOVERY_THRESHOLDS,
    DEFAULT_RECOVERY_HOURS,
    NEARLY_DONE_PROGRESS_RATIO,
    PRIMARY_WINDOW_DAYS,
    TRACKED_WINDOWS_DAYS,
)
from src.hevy_client import resolve_exercise_muscles

# Axis 1: Pure physiological recovery / soreness state (never overwritten by weekly quota)
RecoveryStatus = Literal["fresh", "recovering", "resting"]
# Axis 2: Weekly volume completion tier
VolumeTier = Literal["priority", "nearly_done", "done"]

class MuscleExerciseLog(TypedDict):
    exercise_title: str
    workout_id: str | None
    workout_title: str
    start_time: str
    date: str
    hours_ago: float
    windows_days: list[int]
    role: Literal["primary", "secondary"]
    working_sets: int
    credited_sets: float | int

class MuscleStat(TypedDict):
    name: str
    weekly_target: int
    recovery_threshold_hours: float
    sets_by_days: dict[str, float | int]
    sets_7d: float | int
    last_trained: str | None
    hours_since_last: float | None
    recovery_status: RecoveryStatus
    recovery_percent: int
    rest_label: str
    progress_7d: int
    deficit_7d: float | int
    quota_done: bool
    volume_tier: VolumeTier
    recent_exercises: list[MuscleExerciseLog]

class WorkoutSummary(TypedDict):
    id: str | None
    title: str
    start_time: str
    date: str
    hours_ago: float
    total_sets: int
    muscles: list[str]

class TodayRecommendation(TypedDict):
    focus_muscles: list[str]
    headline: str
    summary: str

class AnalysisResult(TypedDict):
    generated_at: str
    generated_at_iso: str
    primary_window_days: int
    windows_days: list[int]
    today_recommendation: TodayRecommendation
    muscles: list[MuscleStat]
    recent_workouts: list[WorkoutSummary]


def parse_iso(dt_str: str) -> datetime:
    """Parses an ISO format date string into a timezone-aware UTC datetime."""
    if not dt_str:
        return datetime.now(timezone.utc)
    # Python 3.11+ standard library natively supports 'Z' and offset formats
    dt = datetime.fromisoformat(dt_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def clean_val(v: float) -> int | float:
    """Clean numerical formatting (format whole numbers as ints, fractional as floats)."""
    r = round(v, 1)
    return int(r) if r % 1 == 0 else r


def is_working_set(s: dict) -> bool:
    """
    Determines if a set is a valid working set (excludes warmups).
    Supports Hevy API v1's 'type' field ('normal', 'failure', 'dropset', 'warmup')
    as well as legacy / alternative 'set_type' ('drop_set', 'warm_up').
    """
    if not isinstance(s, dict):
        return False
    if s.get("is_warmup") is True or s.get("warmup") is True:
        return False
    raw_type = s.get("set_type")
    if raw_type is None:
        raw_type = s.get("type")
    if raw_type is None:
        return True  # Default untyped sets count as normal working sets
    norm_type = str(raw_type).strip().lower()
    return norm_type in ("normal", "failure", "drop_set", "dropset")


def _normalize_windows(
    windows_days: list[int] | None,
    primary_window_days: int | None
) -> tuple[int, list[int]]:
    """Normalizes primary and tracked day windows, ensuring primary is always included."""
    primary = int(primary_window_days) if primary_window_days is not None else int(PRIMARY_WINDOW_DAYS)
    if primary <= 0:
        raise ValueError("primary_window_days must be a positive integer.")

    raw_windows = list(windows_days) if windows_days is not None else list(TRACKED_WINDOWS_DAYS)
    seen: set[int] = set()
    ordered: list[int] = []
    for w in raw_windows:
        day_int = int(w)
        if day_int <= 0:
            raise ValueError("All windows_days entries must be positive integers.")
        if day_int not in seen:
            seen.add(day_int)
            ordered.append(day_int)

    if primary not in seen:
        ordered.insert(0, primary)

    return primary, ordered


def _init_muscle_stats(
    weekly_goals: dict[str, int],
    recovery_thresholds: dict[str, float],
    tracked_windows: list[int],
    primary_window_days: int = PRIMARY_WINDOW_DAYS
) -> dict[str, dict]:
    """Initializes tracking structures for each configured muscle group."""
    muscle_stats = {}
    for muscle, target in weekly_goals.items():
        threshold = recovery_thresholds.get(muscle, DEFAULT_RECOVERY_HOURS)
        muscle_stats[muscle] = {
            "name": muscle,
            "weekly_target": target,
            "recovery_threshold_hours": threshold,
            "sets_by_days": {str(d): 0.0 for d in tracked_windows},
            "sets_7d": 0.0,
            "last_trained": None,
            "hours_since_last": None,
            "recovery_status": "fresh",
            "recovery_percent": 100,
            "rest_label": f"Rested (> {primary_window_days} days)",
            "progress_7d": 0,
            "deficit_7d": target,
            "quota_done": target <= 0,
            "volume_tier": "done" if target <= 0 else "priority",
            "recent_exercises": []
        }
    return muscle_stats


def _process_workout_history(
    workouts: list[dict],
    muscle_stats: dict[str, dict],
    now: datetime,
    tracked_windows: list[int],
    api_key: str | None = None
) -> list[WorkoutSummary]:
    """
    Processes workout history chronologically descending, accumulating volume
    into configured day-indexed rolling windows and updating the latest recovery timestamp.
    """
    processed_workouts: list[WorkoutSummary] = []
    sorted_workouts = sorted(workouts, key=lambda x: parse_iso(x.get("start_time")), reverse=True)

    for w in sorted_workouts:
        w_time = parse_iso(w.get("start_time"))
        hours_ago = max(0.0, (now - w_time).total_seconds() / 3600.0)
        days_ago = hours_ago / 24.0
        w_id = w.get("id")
        w_title = w.get("title") or "Workout Session"
        w_iso = w_time.isoformat()
        w_date = w_time.strftime("%Y-%m-%d %H:%M")

        workout_muscles_hit = set()
        total_working_sets = 0

        for ex in w.get("exercises", []):
            # Count working sets (exclude warmups)
            working_sets = sum(1 for s in ex.get("sets", []) if is_working_set(s))
            if working_sets == 0:
                continue

            total_working_sets += working_sets

            title = ex.get("title", "")
            template_id = ex.get("exercise_template_id")
            muscle_weights = resolve_exercise_muscles(title, template_id=template_id, api_key=api_key)

            for m, weight in muscle_weights.items():
                if m in muscle_stats:
                    workout_muscles_hit.add(m)
                    # Update most recent workout timestamp
                    if muscle_stats[m]["last_trained"] is None or w_time > muscle_stats[m]["last_trained"]:
                        muscle_stats[m]["last_trained"] = w_time
                        muscle_stats[m]["hours_since_last"] = round(hours_ago, 1)

                    # Day-indexed rolling volume windows (1.0 primary, 0.5 secondary)
                    earned = working_sets * weight
                    eligible_windows: list[int] = []
                    for window_days in tracked_windows:
                        if days_ago <= float(window_days):
                            muscle_stats[m]["sets_by_days"][str(window_days)] += earned
                            eligible_windows.append(window_days)

                    if eligible_windows:
                        muscle_stats[m]["recent_exercises"].append({
                            "exercise_title": title or "Exercise",
                            "workout_id": w_id,
                            "workout_title": w_title,
                            "start_time": w_iso,
                            "date": w_date,
                            "hours_ago": round(hours_ago, 1),
                            "windows_days": eligible_windows,
                            "role": "primary" if weight >= 1.0 else "secondary",
                            "working_sets": working_sets,
                            "credited_sets": clean_val(earned),
                        })

        processed_workouts.append({
            "id": w_id,
            "title": w_title,
            "start_time": w_iso,
            "date": w_date,
            "hours_ago": round(hours_ago, 1),
            "total_sets": total_working_sets,
            "muscles": sorted(list(workout_muscles_hit))
        })

    return processed_workouts


def _evaluate_recovery_and_deficits(
    muscle_stats: dict[str, dict],
    primary_window_days: int = PRIMARY_WINDOW_DAYS,
    default_recovery_hours: float = DEFAULT_RECOVERY_HOURS
) -> None:
    """
    Evaluates physiological recovery status and volume deficits for all muscle groups.
    Updates muscle_stats in place.
    """
    primary_key = str(primary_window_days)

    for stat in muscle_stats.values():
        hrs = stat["hours_since_last"]
        threshold = stat.get("recovery_threshold_hours", default_recovery_hours)
        half_recovery = threshold / 2.0

        # Convert datetime to ISO string for clean JSON serialization
        if stat["last_trained"]:
            stat["last_trained"] = stat["last_trained"].isoformat()

        # Format day-indexed volume table and primary window alias
        stat["sets_by_days"] = {
            day_key: clean_val(val)
            for day_key, val in stat["sets_by_days"].items()
        }
        primary_sets = stat["sets_by_days"].get(primary_key, 0)
        stat["sets_7d"] = primary_sets

        target = stat["weekly_target"]
        stat["progress_7d"] = round((primary_sets / target) * 100) if target > 0 else 100
        stat["deficit_7d"] = clean_val(max(0.0, target - primary_sets))

        # Axis 2 — Weekly Volume Completion Tier (independent of biological soreness):
        quota_done = stat["deficit_7d"] == 0
        stat["quota_done"] = quota_done
        if quota_done:
            stat["volume_tier"] = "done"
        elif target > 0 and (primary_sets / target) >= NEARLY_DONE_PROGRESS_RATIO:
            stat["volume_tier"] = "nearly_done"
        else:
            stat["volume_tier"] = "priority"

        # Axis 1 — Pure Biological Recovery / Soreness State (never overwritten by quota_done):
        if hrs is None:
            stat["recovery_status"] = "fresh"
            stat["recovery_percent"] = 100
            stat["hours_since_last"] = 999.0
            stat["rest_label"] = f"Rested (> {primary_window_days} days)"
        elif hrs >= threshold:
            stat["recovery_status"] = "fresh"
            stat["recovery_percent"] = 100
            days = round(hrs / 24.0, 1)
            stat["rest_label"] = f"{days}d ago ({int(hrs)}h)"
        elif hrs >= half_recovery:
            stat["recovery_status"] = "recovering"
            stat["recovery_percent"] = round((hrs / threshold) * 100)
            stat["rest_label"] = f"{int(hrs)}h ago (Recovering)"
        else:
            stat["recovery_status"] = "resting"
            stat["recovery_percent"] = round((hrs / threshold) * 100)
            stat["rest_label"] = f"{int(hrs)}h ago (Resting)"


def _generate_recommendation(
    muscle_stats: dict[str, dict],
    primary_window_days: int = PRIMARY_WINDOW_DAYS
) -> TodayRecommendation:
    """
    Ranks fresh incomplete muscles by largest remaining volume deficit and generates
    the actionable focus headline and summary.
    """
    fresh_muscles = [
        s for s in muscle_stats.values()
        if s["recovery_status"] == "fresh" and not s["quota_done"] and s["deficit_7d"] > 0
    ]
    # Priority ranking: largest deficit first, tiebreak with fewest sets done
    fresh_muscles.sort(key=lambda x: (x["deficit_7d"], -x["sets_7d"]), reverse=True)

    recommended_focus = [m["name"] for m in fresh_muscles][:4]

    if recommended_focus:
        headline = f"Today's Focus: {', '.join(recommended_focus)}"
        summary = (
            "These muscles have had full required rest and are currently highest priority "
            f"for your rolling {primary_window_days}-day volume goals."
        )
    else:
        all_done = all(s["quota_done"] for s in muscle_stats.values())
        if all_done:
            headline = "All Muscle Targets Completed! 🎉"
            summary = "You have hit your weekly set volume for all muscle groups. Focus on rest or light active recovery."
        else:
            headline = "All Muscles Resting or Recovering"
            summary = "You have muscles needing volume, but they are currently resting or recovering. Take today for recovery."

    return {
        "focus_muscles": recommended_focus,
        "headline": headline,
        "summary": summary
    }


def _sort_muscles_by_priority(muscle_stats: dict[str, dict]) -> list[MuscleStat]:
    """
    Sorts muscles into guaranteed priority order for frontend delivery:
    1. Incomplete quota muscles first: Fresh (descending deficit) -> Recovering -> Resting
    2. Completed quota muscles (quota_done=True) at the bottom, preserving true soreness state
    """
    status_priority = {"fresh": 0, "recovering": 1, "resting": 2}
    return sorted(
        muscle_stats.values(),
        key=lambda x: (
            1 if x.get("quota_done") else 0,
            status_priority.get(x["recovery_status"], 99),
            -x["deficit_7d"],
            x["name"],
        )
    )


def analyze_workouts(
    workouts: list[dict],
    weekly_goals: dict = None,
    recovery_thresholds: dict = None,
    current_time: datetime = None,
    api_key: str = None,
    windows_days: list[int] = None,
    primary_window_days: int = None
) -> AnalysisResult:
    """
    Analyzes workout logs to determine recovery states, volume deficits, and recommendations.
    Accepts optional current_time, api_key, and day-window configurations.
    """
    weekly_goals = weekly_goals or DEFAULT_WEEKLY_GOALS
    recovery_thresholds = recovery_thresholds or DEFAULT_RECOVERY_THRESHOLDS
    now = current_time or datetime.now(timezone.utc)
    primary_window, tracked_windows = _normalize_windows(windows_days, primary_window_days)

    # 1. Initialize stats structure
    muscle_stats = _init_muscle_stats(
        weekly_goals, recovery_thresholds, tracked_windows, primary_window_days=primary_window
    )

    # 2. Accumulate workout volume and update latest session timestamps
    processed_workouts = _process_workout_history(
        workouts, muscle_stats, now, tracked_windows, api_key=api_key
    )

    # 3. Compute recovery status, percentages, and deficits
    _evaluate_recovery_and_deficits(muscle_stats, primary_window_days=primary_window)

    # 4. Generate focus recommendation headline
    recommendation = _generate_recommendation(muscle_stats, primary_window_days=primary_window)

    # 5. Order muscles for delivery
    sorted_muscles = _sort_muscles_by_priority(muscle_stats)

    return {
        "generated_at": now.strftime("%Y-%m-%d %H:%M UTC"),
        "generated_at_iso": now.isoformat(),
        "primary_window_days": primary_window,
        "windows_days": tracked_windows,
        "today_recommendation": recommendation,
        "muscles": sorted_muscles,
        "recent_workouts": processed_workouts[:6]
    }
