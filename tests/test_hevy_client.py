import unittest
from unittest.mock import patch, MagicMock
import urllib.error
import json
import io
from src.config import (
    DEFAULT_WEEKLY_GOALS,
    DEFAULT_RECOVERY_THRESHOLDS,
    RECOVERY_THRESHOLD_HOURS,
)
from src.hevy_client import (
    get_workouts,
    normalize_hevy_muscle,
    refine_exercise_muscle_weights,
    resolve_exercise_muscles,
    load_templates_cache,
    fetch_template_from_hevy,
)
from tests.mock_data import generate_mock_workouts

class TestConfig(unittest.TestCase):
    def test_weekly_goals_exist(self):
        self.assertIn("Upper Chest", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Mid / Lower Chest", DEFAULT_WEEKLY_GOALS)
        self.assertNotIn("Chest", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Lats", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Upper / Mid Back", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Lower Back", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Quads", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Hamstrings", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Front Delts", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Side Delts", DEFAULT_WEEKLY_GOALS)
        self.assertIn("Rear Delts", DEFAULT_WEEKLY_GOALS)
        self.assertNotIn("Shoulders", DEFAULT_WEEKLY_GOALS)
        self.assertNotIn("Abs / Core", DEFAULT_WEEKLY_GOALS)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Upper Chest"], 6)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Mid / Lower Chest"], 10)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Lower Back"], 4)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Quads"], 8)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Biceps"], 12)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Triceps"], 12)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Front Delts"], 6)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Side Delts"], 6)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Rear Delts"], 6)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Abs"], 9)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Obliques"], 6)
        self.assertEqual(DEFAULT_WEEKLY_GOALS["Calves"], 3)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Upper Chest"], 48.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Mid / Lower Chest"], 48.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Lower Back"], 48.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Front Delts"], 24.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Side Delts"], 24.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Rear Delts"], 24.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Quads"], 72.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Hamstrings"], 72.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Biceps"], 36.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Abs"], 24.0)
        self.assertEqual(DEFAULT_RECOVERY_THRESHOLDS["Obliques"], 24.0)
        self.assertEqual(RECOVERY_THRESHOLD_HOURS, 48.0)

class TestHevyClientAndTemplates(unittest.TestCase):
    def test_normalize_hevy_muscle(self):
        """Verifies Hevy raw API muscle strings normalize to our standard groups."""
        self.assertEqual(normalize_hevy_muscle("quadriceps"), "Quads")
        self.assertEqual(normalize_hevy_muscle("quads"), "Quads")
        self.assertEqual(normalize_hevy_muscle("lats"), "Lats")
        self.assertEqual(normalize_hevy_muscle("upper_back"), "Upper / Mid Back")
        self.assertEqual(normalize_hevy_muscle("traps"), "Upper / Mid Back")
        self.assertEqual(normalize_hevy_muscle("lower_back"), "Lower Back")
        self.assertEqual(normalize_hevy_muscle("forearms"), "Biceps")
        self.assertEqual(normalize_hevy_muscle("adductors"), "Hip Adductors")
        self.assertEqual(normalize_hevy_muscle("abductors"), "Hip Abductors")
        self.assertEqual(normalize_hevy_muscle("abdominals"), "Abs")
        self.assertEqual(normalize_hevy_muscle("obliques"), "Obliques")
        self.assertEqual(normalize_hevy_muscle("shoulders"), "Shoulders")
        self.assertIsNone(normalize_hevy_muscle("unknown_muscle"))

    def test_load_templates_cache(self):
        """Verifies that templates cache loads from disk."""
        cache = load_templates_cache()
        self.assertIsInstance(cache, dict)
        self.assertIn("mock-wall-sit", cache)
        self.assertEqual(cache["mock-wall-sit"]["muscles"], ["Quads"])

    def test_resolve_exercise_muscles_from_cache(self):
        """Verifies that templates in cache resolve directly with primary (1.0) and secondary (0.5) weights."""
        self.assertEqual(resolve_exercise_muscles("Wall Sit", template_id="mock-wall-sit"), {"Quads": 1.0})
        self.assertEqual(resolve_exercise_muscles("Barbell Squat", template_id="mock-squat"), {"Quads": 1.0, "Glutes": 0.5})
        self.assertEqual(
            resolve_exercise_muscles("Flat Bench Press", template_id="mock-bench"),
            {"Mid / Lower Chest": 1.0, "Triceps": 0.5},
        )
        self.assertEqual(
            resolve_exercise_muscles("Incline Bench Press (Smith Machine)", template_id="mock-incline-bench"),
            {"Upper Chest": 1.0, "Front Delts": 0.5, "Triceps": 0.5},
        )
        self.assertEqual(
            resolve_exercise_muscles("Overhead Press", template_id="mock-ohp"),
            {"Front Delts": 1.0, "Side Delts": 0.5, "Triceps": 0.5},
        )
        self.assertEqual(
            resolve_exercise_muscles("Lateral Raise (Dumbbell)", template_id="mock-lateral-raise"),
            {"Side Delts": 1.0},
        )
        self.assertEqual(
            resolve_exercise_muscles("Rear Delt Reverse Fly (Machine)", template_id="mock-rear-delt-fly"),
            {"Rear Delts": 1.0, "Upper / Mid Back": 0.5},
        )
        self.assertEqual(
            resolve_exercise_muscles("Delts Machine", template_id=None),
            {"Side Delts": 1.0},
        )
        self.assertEqual(
            resolve_exercise_muscles("Romanian Deadlift (Barbell)", template_id="mock-rdl"),
            {"Hamstrings": 1.0, "Glutes": 0.5, "Lower Back": 0.5},
        )
        self.assertEqual(
            resolve_exercise_muscles("Ab Wheel", template_id="mock-ab-wheel"),
            {"Abs": 1.0},
        )
        self.assertEqual(
            resolve_exercise_muscles("Russian Twist (Weighted)", template_id="mock-russian-twist"),
            {"Obliques": 1.0},
        )

    def test_refine_abs_vs_obliques_and_custom_overrides(self):
        """Verifies rectus abs vs. obliques title refinement and explicit override precedence."""
        abs_titles = [
            "Ab Wheel",
            "Dragonfly",
            "Hollow Rock",
            "Leg Raise Parallel Bars",
            "Sit Up Leg Straight 🏊 (str Hands)",
            "Swissball Crunch Body",
            "Toe Touch",
        ]
        for title in abs_titles:
            self.assertEqual(
                refine_exercise_muscle_weights(title, {"Abs": 1.0}),
                {"Abs": 1.0},
                f"Expected rectus Abs for '{title}'",
            )

        oblique_titles = [
            "Heel Taps",
            "Russian Twist (Weighted)",
            "Side Bend (Weighted)",
            "Side Plank",
            "Cable Woodchopper",
            "Cable Wood Chopper",
            "Oblique Crunch",
            "Pallof Press",
            "Custom Core Move [Obliques]",
        ]
        for title in oblique_titles:
            self.assertEqual(
                refine_exercise_muscle_weights(title, {"Abs": 1.0}),
                {"Obliques": 1.0},
                f"Expected Obliques for '{title}'",
            )

        # Non-abdominal exercises with "Side" in title must never turn into Obliques
        self.assertEqual(
            refine_exercise_muscle_weights("Side Lateral Raise", {"Shoulders": 1.0}),
            {"Side Delts": 1.0},
        )

        # Explicit custom title override takes precedence
        overrides = {"custom lumbar hold": {"Lower Back": 1.0}}
        self.assertEqual(
            refine_exercise_muscle_weights("Custom Lumbar Hold", {"Upper / Mid Back": 1.0}, overrides=overrides),
            {"Lower Back": 1.0},
        )

    def test_refine_upper_chest_vs_mid_lower_chest(self):
        """Verifies chest angle classification across incline/low-to-high vs. flat/mid/decline exercises."""
        upper_chest_titles = [
            "Incline Bench Press (Barbell)",
            "Incline Bench Press (Smith Machine)",
            "Incline Dumbbell Fly",
            "Low-to-High Cable Fly",
            "Low to High Cable Crossover",
            "Decline Push Up",
            "Decline Push-Up",
            "Feet-Elevated Push Ups",
            "Custom Pec Press [Upper]",
            "Custom Pec Press [Upper Chest]",
        ]
        for title in upper_chest_titles:
            self.assertEqual(
                refine_exercise_muscle_weights(title, {"Chest": 1.0, "Triceps": 0.5}),
                {"Upper Chest": 1.0, "Triceps": 0.5},
                f"Expected Upper Chest for '{title}'",
            )

        mid_lower_chest_titles = [
            "Bench Press (Barbell)",
            "Cable Fly Crossovers (Malta - Middle)",
            "Deep Explosive Push Ups",
            "Floor Press (Dumbbell)",
            "Push Up",
            "Incline Push Up",
            "Incline Push-Up",
            "Incline Wide Push Up",
            "Single-Arm Chest Fly (Machine)",
            "Single-Arm Chest Fly (Machine) (Posnania)",
            "Decline Bench Press (Barbell)",
            "High-to-Low Cable Fly",
            "Chest Dip",
            "Custom Incline Machine [Mid]",
            "Custom Incline Machine [Lower]",
            "Dumbbell Pullover [Upper Back]",
        ]
        for title in mid_lower_chest_titles:
            self.assertEqual(
                refine_exercise_muscle_weights(title, {"Chest": 1.0, "Triceps": 0.5}),
                {"Mid / Lower Chest": 1.0, "Triceps": 0.5},
                f"Expected Mid / Lower Chest for '{title}'",
            )

    def test_refine_shoulders_three_heads_and_delts_machine_override(self):
        """Verifies Front, Side, and Rear Delts classification across pressing, raises, pulls, and overrides."""
        # 1. Secondary Shoulders on chest pressing -> Front Delts (0.5x)
        for press_title in (
            "Bench Press (Barbell)",
            "Deep Explosive Push Ups",
            "Floor Press (Dumbbell)",
            "Push Up",
        ):
            self.assertEqual(
                refine_exercise_muscle_weights(press_title, {"Chest": 1.0, "Shoulders": 0.5, "Triceps": 0.5}),
                {"Mid / Lower Chest": 1.0, "Front Delts": 0.5, "Triceps": 0.5},
            )

        self.assertEqual(
            refine_exercise_muscle_weights(
                "Incline Bench Press (Barbell)",
                {"Chest": 1.0, "Shoulders": 0.5, "Triceps": 0.5},
            ),
            {"Upper Chest": 1.0, "Front Delts": 0.5, "Triceps": 0.5},
        )

        # 2. Secondary Shoulders on back rowing (including Hammer Strength Iso-Lateral machines) -> Rear Delts (0.5x)
        for row_title in (
            "Seated Row (Machine)",
            "Iso-Lateral Row (Machine)",
            "Iso-Lateral High Row (Machine)",
            "Iso Lateral Low Row",
        ):
            self.assertEqual(
                refine_exercise_muscle_weights(
                    row_title,
                    {"Upper / Mid Back": 1.0, "Shoulders": 0.5, "Biceps": 0.5},
                ),
                {"Upper / Mid Back": 1.0, "Rear Delts": 0.5, "Biceps": 0.5},
                f"Expected Rear Delts secondary credit for '{row_title}'",
            )

        # Iso-Lateral chest/front movements must not misclassify "Iso-Lateral" as Side Delts
        self.assertEqual(
            refine_exercise_muscle_weights(
                "Iso-Lateral Chest Fly (Machine)",
                {"Chest": 1.0, "Shoulders": 0.5},
            ),
            {"Mid / Lower Chest": 1.0, "Front Delts": 0.5},
        )
        self.assertEqual(
            refine_exercise_muscle_weights("Iso-Lateral Front Raise", {"Shoulders": 1.0}),
            {"Front Delts": 1.0},
        )
        self.assertEqual(
            refine_exercise_muscle_weights("Iso-Lateral Lateral Raise (Machine)", {"Shoulders": 1.0}),
            {"Side Delts": 1.0},
        )

        # 3. Overhead / shoulder presses -> Front Delts (1.0x) + Side Delts (0.5x)
        for ohp_title in (
            "Overhead Press (Smith Machine)",
            "Seated Shoulder Press (Machine) (Posnania)",
            "Arnold Press (Dumbbell)",
            "Iso-Lateral Shoulder Press (Machine)",
        ):
            self.assertEqual(
                refine_exercise_muscle_weights(ohp_title, {"Shoulders": 1.0, "Triceps": 0.5}),
                {"Front Delts": 1.0, "Side Delts": 0.5, "Triceps": 0.5},
            )

        # 4. Front Delt isolations -> Front Delts (1.0x)
        for front_title in ("Plate Front Raise", "Seated Front Raise (Dumbbell)", "Cable Raise [Front]"):
            self.assertEqual(
                refine_exercise_muscle_weights(front_title, {"Shoulders": 1.0}),
                {"Front Delts": 1.0},
            )

        # 5. Side Delt isolations & Delts Machine override -> Side Delts (1.0x)
        for side_title in (
            "Lateral Raise (Dumbbell)",
            "Seated Lateral Raise (Dumbbell)",
            "High Pull Cable (Middle) Malta",
            "Upright Row (Cable)",
            "Delts Machine",
            "Custom Machine [Side]",
        ):
            self.assertEqual(
                refine_exercise_muscle_weights(side_title, {"Shoulders": 1.0}),
                {"Side Delts": 1.0},
                f"Expected Side Delts for '{side_title}'",
            )

        # 6. Combo Front -> Lateral Raise -> 0.5x Front + 0.5x Side
        self.assertEqual(
            refine_exercise_muscle_weights("Front -> Lateral Raise", {"Shoulders": 1.0}),
            {"Front Delts": 0.5, "Side Delts": 0.5},
        )

        # 7. Rear Delt isolations (including multi-modifier bent-over raises & equipment-qualified reverse flies) -> Rear Delts (1.0x)
        for rear_title in (
            "Rear Delt Reverse Fly (Machine)",
            "Rear Delt Reverse Fly (Machine) (Posnania)",
            "Reverse Dumbbell Fly",
            "Reverse Cable Fly",
            "Reverse Cable Crossover",
            "Reverse Single-Arm Cable Fly",
            "Face Pull (Cable)",
            "Bent-Over Lateral Raise",
            "Bent-Over Dumbbell Lateral Raise",
            "Bent Over Cable Lateral Raise",
            "Bent-Over Single-Arm Dumbbell Lateral Raise",
            "Custom Fly [Rear]",
        ):
            self.assertEqual(
                refine_exercise_muscle_weights(rear_title, {"Shoulders": 1.0, "Upper / Mid Back": 0.5}),
                {"Rear Delts": 1.0, "Upper / Mid Back": 0.5},
                f"Expected Rear Delts for '{rear_title}'",
            )
            # Also verify without Upper / Mid Back synergist so keyword match stands on its own
            self.assertEqual(
                refine_exercise_muscle_weights(rear_title, {"Shoulders": 1.0}),
                {"Rear Delts": 1.0},
                f"Expected Rear Delts without back synergist for '{rear_title}'",
            )

    def test_resolve_exercise_muscles_by_title_fallback(self):
        """When template_id is missing, falls back to matching known titles in cache."""
        self.assertEqual(resolve_exercise_muscles("Wall Sit", template_id=None), {"Quads": 1.0})
        self.assertEqual(resolve_exercise_muscles("Nonexistent Exercise", template_id=None), {})

    def test_mock_workouts_structure(self):
        workouts = generate_mock_workouts()
        self.assertGreaterEqual(len(workouts), 2)
        for w in workouts:
            self.assertIn("id", w)
            self.assertIn("title", w)
            self.assertIn("start_time", w)
            self.assertIn("exercises", w)
            for ex in w["exercises"]:
                self.assertIn("title", ex)
                self.assertIn("exercise_template_id", ex)
                self.assertIn("sets", ex)

    def test_get_workouts_requires_api_key(self):
        """get_workouts must fail fast if HEVY_API_KEY is missing, preventing silent mock fallbacks in production."""
        with self.assertRaises(ValueError):
            get_workouts(api_key=None)

    @patch("urllib.request.urlopen")
    def test_get_workouts_pagination_and_aggregation(self, mock_urlopen):
        """Verifies get_workouts iterates through pages and aggregates results."""
        cm1 = MagicMock()
        cm1.__enter__.return_value.read.return_value = json.dumps({"workouts": [{"id": "w1", "title": "Session 1"}]}).encode("utf-8")
        cm2 = MagicMock()
        cm2.__enter__.return_value.read.return_value = json.dumps({"workouts": []}).encode("utf-8")

        mock_urlopen.side_effect = [cm1, cm2]

        results = get_workouts(api_key="fake-key", page_count=3)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], "w1")
        self.assertEqual(mock_urlopen.call_count, 2)

    @patch("urllib.request.urlopen")
    def test_get_workouts_handles_http_error(self, mock_urlopen):
        """Verifies get_workouts gracefully breaks on HTTP errors without crashing."""
        err_fp = io.BytesIO(b'{"error": "Unauthorized"}')
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://api.hevyapp.com/v1/workouts",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=err_fp
        )
        results = get_workouts(api_key="invalid-key")
        self.assertEqual(results, [])

    @patch("urllib.request.urlopen")
    def test_fetch_template_from_hevy_success(self, mock_urlopen):
        """Verifies fetching and parsing a template from Hevy API."""
        payload = {
            "exercise_template": {
                "title": "Incline Dumbbell Press",
                "primary_muscle_group": "chest",
                "secondary_muscle_groups": ["shoulders", "triceps"]
            }
        }
        mock_urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(payload).encode("utf-8")

        template = fetch_template_from_hevy("tmpl-123", api_key="fake-key")
        self.assertEqual(template["title"], "Incline Dumbbell Press")
        self.assertEqual(template["primary"], "Chest")
        self.assertIn("Shoulders", template["secondary"])
        self.assertIn("Triceps", template["secondary"])

    @patch("urllib.request.urlopen")
    def test_fetch_template_from_hevy_404_error(self, mock_urlopen):
        """Verifies fetch_template_from_hevy returns empty dict on HTTP error."""
        mock_urlopen.side_effect = urllib.error.HTTPError(
            url="https://api.hevyapp.com/v1/exercise_templates/unknown",
            code=404,
            msg="Not Found",
            hdrs={},
            fp=io.BytesIO(b"Not Found")
        )
        template = fetch_template_from_hevy("unknown", api_key="fake-key")
        self.assertEqual(template, {})

if __name__ == "__main__":
    unittest.main()
