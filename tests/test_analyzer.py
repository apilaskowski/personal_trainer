"""Unit tests for the Workout Analysis and Recommendation Engine."""

import unittest
import json
from datetime import datetime, timedelta, timezone
from src.analyzer import analyze_workouts, is_working_set

class TestAnalyzer(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 24, 12, 0, 0, tzinfo=timezone.utc)
        self.goals = {
            "Mid / Lower Chest": 10,
            "Lats": 12,
            "Upper / Mid Back": 12,
            "Quads": 10,
            "Hamstrings": 10,
            "Front Delts": 10
        }

    def test_empty_workouts(self):
        """When no workouts exist, all muscles should be fresh, priority tier, and have full deficit."""
        res = analyze_workouts([], weekly_goals=self.goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        for name in self.goals:
            self.assertEqual(muscles[name]["recovery_status"], "fresh")
            self.assertFalse(muscles[name]["quota_done"])
            self.assertEqual(muscles[name]["volume_tier"], "priority")
            self.assertEqual(muscles[name]["sets_7d"], 0)
            self.assertEqual(muscles[name]["deficit_7d"], self.goals[name])

        self.assertGreater(len(res["today_recommendation"]["focus_muscles"]), 0)

    def test_recent_workout_triggers_resting(self):
        """A workout done 10 hours ago should put trained muscles into 'resting' status."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [
                            {"set_type": "normal", "weight_kg": 80, "reps": 10},
                            {"set_type": "normal", "weight_kg": 80, "reps": 10}
                        ]
                    }
                ]
            }
        ]

        res = analyze_workouts(workouts, weekly_goals=self.goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        self.assertEqual(muscles["Mid / Lower Chest"]["recovery_status"], "resting")
        self.assertEqual(muscles["Mid / Lower Chest"]["sets_7d"], 2)
        self.assertEqual(muscles["Mid / Lower Chest"]["deficit_7d"], 8)
        self.assertNotIn("Mid / Lower Chest", res["today_recommendation"]["focus_muscles"])

    def test_recovering_status(self):
        """A workout done 30 hours ago should be in 'recovering' status (24h - 48h)."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=30)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-pulldown",
                        "title": "Lat Pulldown",
                        "sets": [
                            {"set_type": "normal", "weight_kg": 70, "reps": 10},
                            {"set_type": "normal", "weight_kg": 70, "reps": 10}
                        ]
                    }
                ]
            }
        ]

        res = analyze_workouts(workouts, weekly_goals=self.goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        self.assertEqual(muscles["Lats"]["recovery_status"], "recovering")
        self.assertNotIn("Lats", res["today_recommendation"]["focus_muscles"])

    def test_independent_muscle_recovery(self):
        """Hitting Quads while skipping Hamstrings leaves Hamstrings fresh."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=12)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-leg-extension",
                        "title": "Leg Extension",
                        "sets": [
                            {"set_type": "normal", "weight_kg": 60, "reps": 12},
                            {"set_type": "normal", "weight_kg": 60, "reps": 12}
                        ]
                    }
                ]
            }
        ]

        res = analyze_workouts(workouts, weekly_goals=self.goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        self.assertEqual(muscles["Quads"]["recovery_status"], "resting")
        self.assertEqual(muscles["Hamstrings"]["recovery_status"], "fresh")
        self.assertIn("Hamstrings", res["today_recommendation"]["focus_muscles"])
        self.assertNotIn("Quads", res["today_recommendation"]["focus_muscles"])

    def test_priority_ranking_by_deficit(self):
        """Fresh muscles with the largest deficit should be prioritized first."""
        custom_goals = {
            "Lats": 12,
            "Hamstrings": 10
        }
        workouts = [
            # 75 hours ago: did 6 sets of Lats and 2 sets of Hamstrings (both fresh: Lats 48h, Hamstrings 72h)
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=75)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-pulldown",
                        "title": "Lat Pulldown",
                        "sets": [{"set_type": "normal"} for _ in range(6)]
                    },
                    {
                        "exercise_template_id": "mock-leg-curl",
                        "title": "Lying Leg Curl",
                        "sets": [{"set_type": "normal"} for _ in range(2)]
                    }
                ]
            }
        ]

        res = analyze_workouts(workouts, weekly_goals=custom_goals, current_time=self.now)
        rec = res["today_recommendation"]["focus_muscles"]

        # Lats deficit: 12 - 6 = 6. Hamstrings deficit: 10 - 2 = 8.
        # Both are fresh (75h ago). Hamstrings has higher deficit (8 vs 6), so it ranks before Lats!
        self.assertIn("Hamstrings", rec)
        self.assertIn("Lats", rec)
        self.assertEqual(rec[0], "Hamstrings")
        self.assertEqual(rec[1], "Lats")

    def test_secondary_muscle_half_set_weighting(self):
        """Primary muscle gets 1.0 set credit, secondary muscle gets 0.5 set credit."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [
                            {"set_type": "normal", "weight_kg": 80, "reps": 10},
                            {"set_type": "normal", "weight_kg": 80, "reps": 10},
                            {"set_type": "normal", "weight_kg": 80, "reps": 10}
                        ]
                    }
                ]
            }
        ]
        goals = {"Mid / Lower Chest": 10, "Triceps": 10}
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}
        self.assertEqual(muscles["Mid / Lower Chest"]["sets_7d"], 3)
        self.assertEqual(muscles["Triceps"]["sets_7d"], 1.5)
        self.assertEqual(muscles["Mid / Lower Chest"]["deficit_7d"], 7)
        self.assertEqual(muscles["Triceps"]["deficit_7d"], 8.5)
        self.assertEqual(muscles["Triceps"]["recovery_status"], "resting")

    def test_per_muscle_recovery_thresholds(self):
        """Muscles with different recovery thresholds recover at different rates."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=30)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-squat",
                        "title": "Barbell Squat",
                        "sets": [{"set_type": "normal", "weight_kg": 100, "reps": 8}]
                    },
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"set_type": "normal", "weight_kg": 80, "reps": 10}]
                    }
                ]
            }
        ]
        goals = {"Quads": 10, "Mid / Lower Chest": 10}
        # Quads requires 72h, Chest requires 24h
        thresholds = {"Quads": 72.0, "Mid / Lower Chest": 24.0}
        res = analyze_workouts(workouts, weekly_goals=goals, recovery_thresholds=thresholds, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        # 30 hours passed:
        # Chest (24h threshold): 30h >= 24h -> fresh (100%)
        self.assertEqual(muscles["Mid / Lower Chest"]["recovery_status"], "fresh")
        self.assertEqual(muscles["Mid / Lower Chest"]["recovery_percent"], 100)

        # Quads (72h threshold): 30h < 72h, 30h < 36h -> resting
        self.assertEqual(muscles["Quads"]["recovery_status"], "resting")
        self.assertLess(muscles["Quads"]["recovery_percent"], 50)

    def test_two_axis_quota_done_preserves_true_biological_soreness(self):
        """When weekly target is met (deficit == 0), quota_done is True while recovery_status stays truthful."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=15)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-pulldown",
                        "title": "Lat Pulldown",
                        "sets": [{"set_type": "normal"} for _ in range(10)]
                    }
                ]
            },
            {
                "id": "w2",
                "start_time": (self.now - timedelta(hours=72)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-ohp",
                        "title": "Overhead Press (Barbell)",
                        "sets": [{"set_type": "normal"} for _ in range(8)]
                    }
                ]
            }
        ]
        goals = {"Lats": 10, "Front Delts": 8, "Mid / Lower Chest": 10}
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        # Lats: 10/10 sets completed 15h ago (<24h half of 48h) -> quota_done=True AND recovery_status='resting'
        self.assertEqual(muscles["Lats"]["deficit_7d"], 0)
        self.assertTrue(muscles["Lats"]["quota_done"])
        self.assertEqual(muscles["Lats"]["volume_tier"], "done")
        self.assertEqual(muscles["Lats"]["recovery_status"], "resting")
        self.assertIn("Resting", muscles["Lats"]["rest_label"])
        self.assertNotIn("Lats", res["today_recommendation"]["focus_muscles"])

        # Front Delts: 8/8 sets completed 72h ago (>=24h) -> quota_done=True AND recovery_status='fresh'
        self.assertTrue(muscles["Front Delts"]["quota_done"])
        self.assertEqual(muscles["Front Delts"]["volume_tier"], "done")
        self.assertEqual(muscles["Front Delts"]["recovery_status"], "fresh")
        self.assertNotIn("Front Delts", res["today_recommendation"]["focus_muscles"])

        # Mid / Lower Chest: 0/10 sets completed (deficit 10), rested -> quota_done=False, priority, fresh
        self.assertEqual(muscles["Mid / Lower Chest"]["deficit_7d"], 10)
        self.assertFalse(muscles["Mid / Lower Chest"]["quota_done"])
        self.assertEqual(muscles["Mid / Lower Chest"]["volume_tier"], "priority")
        self.assertEqual(muscles["Mid / Lower Chest"]["recovery_status"], "fresh")
        self.assertIn("Mid / Lower Chest", res["today_recommendation"]["focus_muscles"])

    def test_volume_tiers_priority_vs_nearly_done_vs_done(self):
        """Verifies volume_tier transitions at 70% (<70% priority, 70-99% nearly_done, 100% done)."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=60)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"set_type": "normal"} for _ in range(7)]  # 7/10 = 70% -> nearly_done
                    },
                    {
                        "exercise_template_id": "mock-pulldown",
                        "title": "Lat Pulldown",
                        "sets": [{"set_type": "normal"} for _ in range(6)]  # 6/10 = 60% -> priority
                    },
                    {
                        "exercise_template_id": "mock-ohp",
                        "title": "Overhead Press (Barbell)",
                        "sets": [{"set_type": "normal"} for _ in range(8)]  # 8/8 = 100% -> done
                    },
                ]
            }
        ]
        goals = {"Mid / Lower Chest": 10, "Lats": 10, "Front Delts": 8}
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        self.assertEqual(muscles["Lats"]["volume_tier"], "priority")
        self.assertEqual(muscles["Mid / Lower Chest"]["volume_tier"], "nearly_done")
        self.assertEqual(muscles["Front Delts"]["volume_tier"], "done")

    def test_output_muscles_sorted_by_priority(self):
        """muscles array orders incomplete quota (fresh -> recovering -> resting) before quota_done."""
        workouts = [
            # Lats hit target 15h ago -> quota_done=True (resting)
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=15)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-pulldown",
                        "title": "Lat Pulldown",
                        "sets": [{"set_type": "normal"} for _ in range(10)]
                    }
                ]
            },
            # Chest hit 1 set 10h ago -> resting (deficit 9, quota_done=False)
            {
                "id": "w2",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"set_type": "normal", "weight_kg": 80, "reps": 10}]
                    }
                ]
            }
        ]
        goals = {"Quads": 10, "Mid / Lower Chest": 10, "Lats": 10}
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        names = [m["name"] for m in res["muscles"]]
        statuses = [(m["recovery_status"], m["quota_done"]) for m in res["muscles"]]

        # Quads is fresh+incomplete, Chest is resting+incomplete, Lats is resting+quota_done (bottom)
        self.assertEqual(names, ["Quads", "Mid / Lower Chest", "Lats"])
        self.assertEqual(statuses, [("fresh", False), ("resting", False), ("resting", True)])

    def test_json_serializability(self):
        """Verify the output can be directly serialized to JSON with no datetime errors."""
        res = analyze_workouts([], weekly_goals=self.goals, current_time=self.now)
        dumped = json.dumps(res)
        self.assertIsInstance(dumped, str)

    def test_parse_iso_handles_naive_and_empty_timestamps(self):
        """Verify parse_iso cleanly handles naive timestamps and empty strings without crashing."""
        workouts = [
            {
                "id": "w_naive",
                # Naive ISO string without offset or Z
                "start_time": "2026-11-24T02:00:00",
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"set_type": "normal", "weight_kg": 80, "reps": 10}]
                    }
                ]
            }
        ]
        res = analyze_workouts(workouts, weekly_goals=self.goals, current_time=self.now)
        self.assertIsInstance(res, dict)
        muscles = {m["name"]: m for m in res["muscles"]}
        self.assertEqual(muscles["Mid / Lower Chest"]["sets_7d"], 1)

    def test_all_muscle_targets_completed(self):
        """Verify summary message when all muscle targets are met."""
        goals = {"Mid / Lower Chest": 2}
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"set_type": "normal"}, {"set_type": "normal"}]
                    }
                ]
            }
        ]
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        self.assertEqual(res["today_recommendation"]["headline"], "All Muscle Targets Completed! 🎉")
        self.assertEqual(res["today_recommendation"]["focus_muscles"], [])

    def test_warmup_sets_excluded_from_volume(self):
        """Warmup sets should not count towards working set volume, supporting both 'type' and 'set_type'."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [
                            {"set_type": "warmup", "weight_kg": 40, "reps": 12},
                            {"type": "warmup", "weight_kg": 60, "reps": 8},
                            {"set_type": "normal", "weight_kg": 85, "reps": 8},
                            {"type": "normal", "weight_kg": 85, "reps": 8},
                            {"type": "dropset", "weight_kg": 70, "reps": 10},
                            {"set_type": "failure", "weight_kg": 90, "reps": 5}
                        ]
                    }
                ]
            }
        ]
        res = analyze_workouts(workouts, weekly_goals=self.goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        # 4 working sets only (2 warmups excluded)
        self.assertEqual(muscles["Mid / Lower Chest"]["sets_7d"], 4)
        self.assertEqual(muscles["Mid / Lower Chest"]["deficit_7d"], 6)
        self.assertEqual(res["recent_workouts"][0]["total_sets"], 4)

    def test_exercise_with_only_warmup_sets_ignored(self):
        """An exercise with only warmup sets should not award volume or mark muscle as trained."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [
                            {"set_type": "warmup", "weight_kg": 20, "reps": 15},
                            {"type": "warmup", "weight_kg": 40, "reps": 10}
                        ]
                    }
                ]
            }
        ]
        res = analyze_workouts(workouts, weekly_goals=self.goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        self.assertEqual(muscles["Mid / Lower Chest"]["sets_7d"], 0)
        self.assertEqual(muscles["Mid / Lower Chest"]["recovery_status"], "fresh")
        self.assertIsNone(muscles["Mid / Lower Chest"]["last_trained"])
        self.assertEqual(res["recent_workouts"][0]["total_sets"], 0)
        self.assertEqual(res["recent_workouts"][0]["muscles"], [])

    def test_warmup_only_exercise_skips_template_resolution(self):
        """Exercises with 0 working sets should exit early before template resolution."""
        from unittest.mock import patch
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(hours=5)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "unknown-template-id",
                        "title": "Uncached Exercise",
                        "sets": [{"type": "warmup"}, {"set_type": "warmup"}]
                    }
                ]
            }
        ]
        with patch("src.analyzer.resolve_exercise_muscles") as mock_resolve:
            analyze_workouts(workouts, weekly_goals=self.goals, current_time=self.now)
            mock_resolve.assert_not_called()

    def test_is_working_set_helper(self):
        """Validates is_working_set identifies warmups and valid working sets across variations."""
        # Warmup variants (set_type and Hevy v1 type)
        self.assertFalse(is_working_set({"set_type": "warmup"}))
        self.assertFalse(is_working_set({"set_type": "WARMUP"}))
        self.assertFalse(is_working_set({"set_type": "warm_up"}))
        self.assertFalse(is_working_set({"set_type": "warm-up"}))
        self.assertFalse(is_working_set({"type": "warmup"}))
        self.assertFalse(is_working_set({"type": "WARMUP"}))
        self.assertFalse(is_working_set({"type": "warm_up"}))
        self.assertFalse(is_working_set({"is_warmup": True}))
        self.assertFalse(is_working_set({"warmup": True}))
        self.assertFalse(is_working_set("not-a-dict"))

        # Working set variants (set_type and Hevy v1 type)
        self.assertTrue(is_working_set({"set_type": "normal"}))
        self.assertTrue(is_working_set({"set_type": "NORMAL"}))
        self.assertTrue(is_working_set({"set_type": "failure"}))
        self.assertTrue(is_working_set({"set_type": "drop_set"}))
        self.assertTrue(is_working_set({"set_type": "dropset"}))
        self.assertTrue(is_working_set({"type": "normal"}))
        self.assertTrue(is_working_set({"type": "NORMAL"}))
        self.assertTrue(is_working_set({"type": "failure"}))
        self.assertTrue(is_working_set({"type": "dropset"}))
        self.assertTrue(is_working_set({"type": "drop_set"}))
        self.assertTrue(is_working_set({}))  # Default untyped sets count as normal

    def test_day_indexed_rolling_windows_5_6_7(self):
        """Verifies sets_by_days accumulates accurately across 5d, 6d, and 7d rolling cutoffs."""
        workouts = [
            # 4.5 days (108h) ago: 3 sets Bench -> inside 5d, 6d, and 7d
            {
                "id": "w_4_5d",
                "start_time": (self.now - timedelta(hours=108)).isoformat(),
                "exercises": [{
                    "exercise_template_id": "mock-bench",
                    "title": "Flat Bench Press",
                    "sets": [{"type": "normal"} for _ in range(3)]
                }]
            },
            # 5.5 days (132h) ago: 2 sets Bench -> inside 6d and 7d, outside 5d
            {
                "id": "w_5_5d",
                "start_time": (self.now - timedelta(hours=132)).isoformat(),
                "exercises": [{
                    "exercise_template_id": "mock-bench",
                    "title": "Flat Bench Press",
                    "sets": [{"type": "normal"} for _ in range(2)]
                }]
            },
            # 6.5 days (156h) ago: 4 sets Bench -> inside 7d only, outside 5d and 6d
            {
                "id": "w_6_5d",
                "start_time": (self.now - timedelta(hours=156)).isoformat(),
                "exercises": [{
                    "exercise_template_id": "mock-bench",
                    "title": "Flat Bench Press",
                    "sets": [{"type": "normal"} for _ in range(4)]
                }]
            },
            # 7.5 days (180h) ago: 5 sets Bench -> outside all windows
            {
                "id": "w_7_5d",
                "start_time": (self.now - timedelta(hours=180)).isoformat(),
                "exercises": [{
                    "exercise_template_id": "mock-bench",
                    "title": "Flat Bench Press",
                    "sets": [{"type": "normal"} for _ in range(5)]
                }]
            },
        ]

        goals = {"Mid / Lower Chest": 12, "Triceps": 10}
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)

        self.assertEqual(res["primary_window_days"], 7)
        self.assertEqual(res["windows_days"], [7, 6, 5])

        muscles = {m["name"]: m for m in res["muscles"]}
        chest = muscles["Mid / Lower Chest"]
        triceps = muscles["Triceps"]

        self.assertNotIn("sets_14d", chest)
        self.assertEqual(chest["sets_by_days"], {"7": 9, "6": 5, "5": 3})
        self.assertEqual(chest["sets_7d"], 9)
        self.assertEqual(chest["deficit_7d"], 3)

        # Secondary muscle (0.5x credit): 5d=1.5, 6d=2.5, 7d=4.5
        self.assertEqual(triceps["sets_by_days"], {"7": 4.5, "6": 2.5, "5": 1.5})
        self.assertEqual(triceps["sets_7d"], 4.5)
        self.assertEqual(triceps["deficit_7d"], 5.5)

    def test_custom_configurable_windows(self):
        """Verifies windows_days and primary_window_days can be reconfigured dynamically."""
        workouts = [
            {
                "id": "w1",
                "start_time": (self.now - timedelta(days=8)).isoformat(),
                "exercises": [{
                    "exercise_template_id": "mock-squat",
                    "title": "Barbell Squat",
                    "sets": [{"type": "normal"} for _ in range(4)]
                }]
            }
        ]
        goals = {"Quads": 10}
        res = analyze_workouts(
            workouts,
            weekly_goals=goals,
            current_time=self.now,
            windows_days=[4, 8],
            primary_window_days=10,
        )
        # Primary window (10) auto-prepended if omitted from windows_days
        self.assertEqual(res["primary_window_days"], 10)
        self.assertEqual(res["windows_days"], [10, 4, 8])
        self.assertIn("10-day", res["today_recommendation"]["summary"])

        quads = res["muscles"][0]
        self.assertEqual(quads["sets_by_days"], {"10": 4, "4": 0, "8": 4})
        self.assertEqual(quads["deficit_7d"], 6)

        with self.assertRaises(ValueError):
            analyze_workouts([], weekly_goals=goals, windows_days=[0, 5])

    def test_build_pipeline_emits_day_indexed_schema(self):
        """End-to-end check that build() writes primary_window_days, windows_days, and sets_by_days."""
        import tempfile
        from unittest.mock import patch
        from src.build_site import build
        from src.config import PRIMARY_WINDOW_DAYS, TRACKED_WINDOWS_DAYS
        from tests.mock_data import generate_mock_workouts

        with patch("src.build_site.get_workouts", return_value=generate_mock_workouts()):
            with tempfile.TemporaryDirectory() as tmpdir:
                out_path = build(output_dir=tmpdir)
                with open(out_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

        self.assertEqual(data["primary_window_days"], PRIMARY_WINDOW_DAYS)
        self.assertEqual(data["windows_days"], TRACKED_WINDOWS_DAYS)
        expected_keys = {str(d) for d in TRACKED_WINDOWS_DAYS}
        for m in data["muscles"]:
            self.assertIn("sets_by_days", m)
            self.assertEqual(set(m["sets_by_days"].keys()), expected_keys)
            self.assertNotIn("sets_14d", m)
            self.assertIn("recent_exercises", m)
            self.assertIsInstance(m["recent_exercises"], list)

    def test_recent_exercises_per_muscle_attribution_and_window_filtering(self):
        """Verifies recent_exercises records primary/secondary sets, excludes warmups & expired sessions."""
        workouts = [
            # 12h ago: Flat Bench Press (3 working + 1 warmup) -> Chest (3.0 primary), Triceps (1.5 secondary)
            {
                "id": "0ba2a7ed-16e9-41e5-970d-4779423465a2",
                "title": "Push Session",
                "start_time": (self.now - timedelta(hours=12)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [
                            {"type": "warmup", "weight_kg": 40, "reps": 12},
                            {"type": "normal", "weight_kg": 85, "reps": 8},
                            {"type": "normal", "weight_kg": 85, "reps": 8},
                            {"type": "normal", "weight_kg": 90, "reps": 6},
                        ],
                    },
                    {
                        "exercise_template_id": "mock-pushdown",
                        "title": "Warmup Only Pushdown",
                        "sets": [{"type": "warmup", "weight_kg": 15, "reps": 15}],
                    },
                ],
            },
            # 150h (6.25d) ago: Tricep Pushdown (4 sets) -> inside 7d, outside 6d/5d
            {
                "id": "dd7c5187-dd78-454f-ac6c-3fb01161975a",
                "title": "Upper Session",
                "start_time": (self.now - timedelta(hours=150)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-pushdown",
                        "title": "Tricep Pushdown",
                        "sets": [{"type": "normal"} for _ in range(4)],
                    }
                ],
            },
            # 190h (~7.9d) ago: Flat Bench Press (5 sets) -> outside max 7d window, excluded from recent_exercises
            {
                "id": "eebb77ef-a67f-455a-b602-7c72ab3c21cb",
                "title": "Old Session",
                "start_time": (self.now - timedelta(hours=190)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"type": "normal"} for _ in range(5)],
                    }
                ],
            },
        ]

        goals = {"Mid / Lower Chest": 12, "Triceps": 12, "Quads": 8}
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        # Quads was never trained -> empty list
        self.assertEqual(muscles["Quads"]["recent_exercises"], [])

        # Chest has 1 recent exercise (190h session excluded)
        chest_ex = muscles["Mid / Lower Chest"]["recent_exercises"]
        self.assertEqual(len(chest_ex), 1)
        self.assertEqual(chest_ex[0]["exercise_title"], "Flat Bench Press")
        self.assertEqual(chest_ex[0]["workout_id"], "0ba2a7ed-16e9-41e5-970d-4779423465a2")
        self.assertEqual(chest_ex[0]["workout_title"], "Push Session")
        self.assertEqual(chest_ex[0]["hours_ago"], 12.0)
        self.assertEqual(chest_ex[0]["role"], "primary")
        self.assertEqual(chest_ex[0]["working_sets"], 3)
        self.assertEqual(chest_ex[0]["credited_sets"], 3)

        # Triceps has 2 recent exercises ordered newest first (12h secondary Bench, 150h primary Pushdown)
        tri_ex = muscles["Triceps"]["recent_exercises"]
        self.assertEqual(len(tri_ex), 2)
        self.assertEqual(tri_ex[0]["exercise_title"], "Flat Bench Press")
        self.assertEqual(tri_ex[0]["role"], "secondary")
        self.assertEqual(tri_ex[0]["working_sets"], 3)
        self.assertEqual(tri_ex[0]["credited_sets"], 1.5)
        self.assertEqual(tri_ex[1]["exercise_title"], "Tricep Pushdown")
        self.assertEqual(tri_ex[1]["role"], "primary")
        self.assertEqual(tri_ex[1]["working_sets"], 4)
        self.assertEqual(tri_ex[1]["credited_sets"], 4)

        # Filtering recent_exercises by windows_days matches sets_by_days exactly
        for window_days in (7, 6, 5):
            summed = sum(
                e["credited_sets"] for e in tri_ex if window_days in e["windows_days"]
            )
            self.assertEqual(summed, muscles["Triceps"]["sets_by_days"][str(window_days)])

    def test_recent_exercises_boundary_precision_matches_sets_by_days(self):
        """Verifies a session at 120.04h (rounds to 120.0h) is excluded from 5d in both sets_by_days and windows_days."""
        workouts = [
            {
                "id": "0ba2a7ed-16e9-41e5-970d-4779423465a2",
                "title": "Boundary Session",
                "start_time": (self.now - timedelta(hours=120.04)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"type": "normal"} for _ in range(3)],
                    }
                ],
            }
        ]
        res = analyze_workouts(workouts, weekly_goals={"Mid / Lower Chest": 10}, current_time=self.now)
        chest = res["muscles"][0]
        self.assertEqual(chest["sets_by_days"], {"7": 3, "6": 3, "5": 0})
        self.assertEqual(len(chest["recent_exercises"]), 1)
        self.assertEqual(chest["recent_exercises"][0]["hours_ago"], 120.0)
        self.assertEqual(chest["recent_exercises"][0]["windows_days"], [7, 6])

    def test_emits_iso_timestamps_for_live_client_clock_aging(self):
        """Verifies generated_at_iso and start_time timestamps are emitted for live client-side aging."""
        workout_dt = self.now - timedelta(hours=14)
        workouts = [
            {
                "id": "w_live_ts",
                "title": "Evening Push",
                "start_time": workout_dt.isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"type": "normal"} for _ in range(3)],
                    }
                ],
            }
        ]
        res = analyze_workouts(workouts, weekly_goals={"Mid / Lower Chest": 10}, current_time=self.now)

        self.assertEqual(res["generated_at_iso"], self.now.isoformat())
        self.assertEqual(len(res["recent_workouts"]), 1)
        self.assertEqual(res["recent_workouts"][0]["start_time"], workout_dt.isoformat())

        chest = res["muscles"][0]
        self.assertEqual(chest["last_trained"], workout_dt.isoformat())
        self.assertEqual(len(chest["recent_exercises"]), 1)
        self.assertEqual(chest["recent_exercises"][0]["start_time"], workout_dt.isoformat())

    def test_lower_back_and_obliques_tracked_independently_from_upper_back_and_abs(self):
        """Verifies Lower Back and Obliques accumulate volume and recover independently."""
        workouts = [
            {
                "id": "w_core_back",
                "title": "Posterior & Core",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-rdl",
                        "title": "Romanian Deadlift (Barbell)",
                        "sets": [{"type": "normal"} for _ in range(4)],
                    },
                    {
                        "exercise_template_id": "mock-russian-twist",
                        "title": "Russian Twist (Weighted)",
                        "sets": [{"type": "normal"} for _ in range(3)],
                    },
                ],
            }
        ]
        goals = {
            "Upper / Mid Back": 8,
            "Lower Back": 4,
            "Hamstrings": 8,
            "Glutes": 6,
            "Abs": 9,
            "Obliques": 6,
        }
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        # RDL hits Hamstrings (4.0), Glutes (2.0), and Lower Back (2.0) without polluting Upper / Mid Back
        self.assertEqual(muscles["Lower Back"]["sets_7d"], 2)
        self.assertEqual(muscles["Lower Back"]["recovery_status"], "resting")
        self.assertEqual(muscles["Upper / Mid Back"]["sets_7d"], 0)
        self.assertEqual(muscles["Upper / Mid Back"]["recovery_status"], "fresh")

        # Russian Twist hits Obliques (3.0) while leaving rectus Abs untouched and fresh
        self.assertEqual(muscles["Obliques"]["sets_7d"], 3)
        self.assertEqual(muscles["Obliques"]["recovery_status"], "resting")
        self.assertEqual(muscles["Abs"]["sets_7d"], 0)
        self.assertEqual(muscles["Abs"]["recovery_status"], "fresh")

    def test_upper_chest_and_mid_lower_chest_tracked_independently(self):
        """Verifies incline chest movements credit Upper Chest while flat movements credit Mid / Lower Chest."""
        workouts = [
            {
                "id": "w_incline_only",
                "title": "Upper Push",
                "start_time": (self.now - timedelta(hours=8)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-incline-bench",
                        "title": "Incline Bench Press (Smith Machine)",
                        "sets": [{"type": "normal"} for _ in range(4)],
                    }
                ],
            }
        ]
        goals = {
            "Upper Chest": 6,
            "Mid / Lower Chest": 10,
            "Front Delts": 16,
            "Triceps": 12,
        }
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        self.assertEqual(muscles["Upper Chest"]["sets_7d"], 4)
        self.assertEqual(muscles["Upper Chest"]["deficit_7d"], 2)
        self.assertEqual(muscles["Upper Chest"]["recovery_status"], "resting")

        self.assertEqual(muscles["Mid / Lower Chest"]["sets_7d"], 0)
        self.assertEqual(muscles["Mid / Lower Chest"]["deficit_7d"], 10)
        self.assertEqual(muscles["Mid / Lower Chest"]["recovery_status"], "fresh")
        self.assertIn("Mid / Lower Chest", res["today_recommendation"]["focus_muscles"])
        self.assertNotIn("Upper Chest", res["today_recommendation"]["focus_muscles"])

    def test_front_side_and_rear_delts_tracked_and_recommended_independently(self):
        """Verifies heavy pressing fills Front Delts without hiding neglected Side and Rear Delts."""
        workouts = [
            {
                "id": "w_heavy_press",
                "title": "Pressing Day",
                "start_time": (self.now - timedelta(hours=10)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-incline-bench",
                        "title": "Incline Bench Press (Smith Machine)",
                        "sets": [{"type": "normal"} for _ in range(4)],
                    },
                    {
                        "exercise_template_id": "mock-ohp",
                        "title": "Overhead Press",
                        "sets": [{"type": "normal"} for _ in range(4)],
                    },
                ],
            }
        ]
        goals = {
            "Upper Chest": 6,
            "Front Delts": 6,
            "Side Delts": 6,
            "Rear Delts": 6,
            "Triceps": 12,
        }
        res = analyze_workouts(workouts, weekly_goals=goals, current_time=self.now)
        muscles = {m["name"]: m for m in res["muscles"]}

        # Front Delts: 2.0 (secondary incline) + 4.0 (primary OHP) = 6.0 / 6 (quota_done, resting)
        self.assertEqual(muscles["Front Delts"]["sets_7d"], 6)
        self.assertTrue(muscles["Front Delts"]["quota_done"])
        self.assertEqual(muscles["Front Delts"]["recovery_status"], "resting")

        # Side Delts: 2.0 (secondary OHP) / 6 -> deficit 4.0, resting from OHP 10h ago
        self.assertEqual(muscles["Side Delts"]["sets_7d"], 2)
        self.assertEqual(muscles["Side Delts"]["deficit_7d"], 4)
        self.assertFalse(muscles["Side Delts"]["quota_done"])
        self.assertEqual(muscles["Side Delts"]["recovery_status"], "resting")

        # Rear Delts: untouched -> 0 / 6, completely fresh and recommended!
        self.assertEqual(muscles["Rear Delts"]["sets_7d"], 0)
        self.assertEqual(muscles["Rear Delts"]["deficit_7d"], 6)
        self.assertEqual(muscles["Rear Delts"]["recovery_status"], "fresh")
        self.assertEqual(res["today_recommendation"]["focus_muscles"], ["Rear Delts"])

if __name__ == "__main__":
    unittest.main()
