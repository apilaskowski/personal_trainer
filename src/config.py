"""
Configuration constants for Personal Trainer.
Defines target weekly working sets and recovery thresholds.
All exercise-to-muscle classifications are handled directly via Hevy API templates.
"""

DEFAULT_WEEKLY_GOALS = {
    "Upper Chest": 6,
    "Mid / Lower Chest": 10,
    "Lats": 10,
    "Upper / Mid Back": 8,
    "Lower Back": 4,
    "Quads": 8,
    "Hamstrings": 8,
    "Glutes": 6,
    "Front Delts": 6,
    "Side Delts": 6,
    "Rear Delts": 6,
    "Biceps": 12,
    "Triceps": 12,
    "Calves": 3,
    "Hip Adductors": 4,
    "Hip Abductors": 4,
    "Abs": 9,
    "Obliques": 6
}

DEFAULT_RECOVERY_HOURS = 48.0
RECOVERY_THRESHOLD_HOURS = 48.0  # Alias for backward compatibility

# Rolling volume window configuration (days)
# PRIMARY_WINDOW_DAYS drives recovery statuses, deficits, and priority recommendations.
# TRACKED_WINDOWS_DAYS defines all day windows computed in sets_by_days and shown as UI toggles.
PRIMARY_WINDOW_DAYS = 7
TRACKED_WINDOWS_DAYS = [7, 6, 5]

# Progress ratio (sets / weekly_target) at which an incomplete muscle transitions
# from high-deficit priority fill to softer "nearly done" fill on the Body Map.
NEARLY_DONE_PROGRESS_RATIO = 0.70

# Recovery threshold hours per muscle group
DEFAULT_RECOVERY_THRESHOLDS = {
    "Upper Chest": 48.0,
    "Mid / Lower Chest": 48.0,
    "Lats": 48.0,
    "Upper / Mid Back": 48.0,
    "Lower Back": 48.0,
    "Quads": 72.0,
    "Hamstrings": 72.0,
    "Glutes": 48.0,
    "Front Delts": 24.0,
    "Side Delts": 24.0,
    "Rear Delts": 24.0,
    "Biceps": 36.0,
    "Triceps": 48.0,
    "Calves": 48.0,
    "Hip Adductors": 48.0,
    "Hip Abductors": 48.0,
    "Abs": 24.0,
    "Obliques": 24.0
}

# Explicit title-level muscle weight overrides (normalized lowercase exercise title -> {muscle: weight})
# for ambiguous custom exercises whose titles do not specify movement angle/plane.
EXERCISE_MUSCLE_OVERRIDES: dict[str, dict[str, float]] = {
    "delts machine": {"Side Delts": 1.0},
}
