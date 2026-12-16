"""Tests for frontend assets, unified status palette, and multi-window status data contracts."""

import os
import re
import unittest
from datetime import datetime, timedelta, timezone

from src.analyzer import analyze_workouts

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_DIR = os.path.join(REPO_ROOT, "public")


class TestFrontendAssetsAndWindowContracts(unittest.TestCase):
    def _read_public_file(self, filename: str) -> str:
        path = os.path.join(PUBLIC_DIR, filename)
        self.assertTrue(os.path.exists(path), f"Missing public asset: {filename}")
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    def test_unified_palette_done_green_ready_blue(self):
        """Verifies style.css maps Done to emerald green and Ready to blue consistently."""
        css = self._read_public_file("style.css")

        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced CSS braces in style.css")

        vars_found = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", css))

        # Done = Emerald Green
        self.assertEqual(vars_found.get("--done-bg"), "#ecfdf5")
        self.assertEqual(vars_found.get("--done-text"), "#059669")
        self.assertEqual(vars_found.get("--done-border"), "#a7f3d0")
        self.assertEqual(vars_found.get("--done-fill"), "#10b981")

        # Ready = Blue (distinct from Done)
        self.assertEqual(vars_found.get("--ready-bg"), "#eff6ff")
        self.assertEqual(vars_found.get("--ready-text"), "#1d4ed8")
        self.assertEqual(vars_found.get("--ready-border"), "#bfdbfe")
        self.assertEqual(vars_found.get("--ready-fill"), "#2563eb")
        self.assertNotEqual(vars_found.get("--done-fill"), vars_found.get("--ready-fill"))

        # Required compact & status rules exist
        for selector in (
            ".muscle-card.status-done",
            ".muscle-card.status-done .sets-count-val",
            ".muscle-card.status-done .sets-done",
            ".muscle-card-compact-progress",
            ".progress-bar-bg.progress-bar-compact",
            ".badge-status.done",
            ".badge-status.ready",
            ".progress-bar-fill.done",
            ".progress-bar-fill.ready",
        ):
            self.assertIn(selector, css)

        # Ensure compact bar rule cannot be overridden by base .progress-bar-bg source order
        self.assertGreater(
            css.index(".progress-bar-bg.progress-bar-compact"),
            css.index(".progress-bar-bg {"),
        )

    def test_app_js_per_window_evaluation_and_compact_cues(self):
        """Verifies app.js implements per-window 4-state status evaluation, sorting, and compact progress cues."""
        js = self._read_public_file("app.js")

        self.assertIn("function evaluateMuscleForWindow(", js)
        self.assertIn("function sortEvaluatedMuscles(", js)
        self.assertIn("function getSetsForWindow(", js)
        self.assertIn("muscle-card-compact-progress", js)
        self.assertIn("progress-bar-compact", js)
        self.assertIn("badge-status ${status}", js)

    def test_cache_busting_and_service_worker_shell_version(self):
        """Verifies index.html asset version tags and sw.js shell cache identifier are present."""
        html = self._read_public_file("index.html")
        sw = self._read_public_file("sw.js")

        css_ver = re.search(r'href="style\.css\?v=(\d+)"', html)
        js_ver = re.search(r'src="app\.js\?v=(\d+)"', html)
        self.assertIsNotNone(css_ver, "style.css version query missing in index.html")
        self.assertIsNotNone(js_ver, "app.js version query missing in index.html")
        self.assertEqual(css_ver.group(1), js_ver.group(1))
        self.assertGreaterEqual(int(css_ver.group(1)), 4)

        sw_cache = re.search(r'const SHELL_CACHE = "pt-shell-v(\d+)";', sw)
        self.assertIsNotNone(sw_cache, "SHELL_CACHE version missing in sw.js")
        self.assertGreaterEqual(int(sw_cache.group(1)), 2)

    def test_analyzer_preserves_recovery_fields_when_7d_is_done_for_5d_6d_reevaluation(self):
        """
        Ensures muscles that are 'done' in 7d still emit exact hours_since_last and
        recovery_threshold_hours so 6d/5d views can re-evaluate Ready/Recovering/Resting/Done.
        """
        now = datetime(2026, 12, 16, 18, 0, 0, tzinfo=timezone.utc)
        goals = {
            "Lats": 10,
            "Chest": 10,
            "Shoulders": 8,
        }
        thresholds = {
            "Lats": 48.0,
            "Chest": 48.0,
            "Shoulders": 24.0,
        }
        workouts = [
            # 6.5 days (156h) ago: 6 sets Lats, 6 sets Chest (included in 7d, ages out in 6d & 5d)
            {
                "id": "w_old",
                "start_time": (now - timedelta(hours=156)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-pulldown",
                        "title": "Lat Pulldown",
                        "sets": [{"type": "normal"} for _ in range(6)],
                    },
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"type": "normal"} for _ in range(6)],
                    },
                ],
            },
            # 60h ago: 4 sets Lats -> 7d total = 10 (done), 6d/5d total = 4 (deficit 6, 60h >= 48h -> ready)
            {
                "id": "w_lats_recent",
                "start_time": (now - timedelta(hours=60)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-pulldown",
                        "title": "Lat Pulldown",
                        "sets": [{"type": "normal"} for _ in range(4)],
                    }
                ],
            },
            # 12h ago: 4 sets Chest -> 7d total = 10 (done), 6d/5d total = 4 (deficit 6, 12h < 24h -> resting)
            # Also 8 sets Overhead Press (Shoulders) -> 7d/6d/5d total = 8 (done across all windows)
            {
                "id": "w_chest_shoulders_recent",
                "start_time": (now - timedelta(hours=12)).isoformat(),
                "exercises": [
                    {
                        "exercise_template_id": "mock-bench",
                        "title": "Flat Bench Press",
                        "sets": [{"type": "normal"} for _ in range(4)],
                    },
                    {
                        "exercise_template_id": "mock-ohp",
                        "title": "Overhead Press (Barbell)",
                        "sets": [{"type": "normal"} for _ in range(8)],
                    },
                ],
            },
        ]

        res = analyze_workouts(
            workouts,
            weekly_goals=goals,
            recovery_thresholds=thresholds,
            current_time=now,
        )
        muscles = {m["name"]: m for m in res["muscles"]}

        # All 3 hit 7d target -> 'done' in primary 7d view
        self.assertEqual(muscles["Lats"]["recovery_status"], "done")
        self.assertEqual(muscles["Chest"]["recovery_status"], "done")
        self.assertEqual(muscles["Shoulders"]["recovery_status"], "done")

        # Lats preserves 60h rest + 48h threshold + sets_by_days={"7": 10, "6": 4, "5": 4}
        self.assertEqual(muscles["Lats"]["sets_by_days"], {"7": 10, "6": 4, "5": 4})
        self.assertEqual(muscles["Lats"]["hours_since_last"], 60.0)
        self.assertEqual(muscles["Lats"]["recovery_threshold_hours"], 48.0)

        # Chest preserves 12h rest + 48h threshold + sets_by_days={"7": 10, "6": 4, "5": 4}
        self.assertEqual(muscles["Chest"]["sets_by_days"], {"7": 10, "6": 4, "5": 4})
        self.assertEqual(muscles["Chest"]["hours_since_last"], 12.0)
        self.assertEqual(muscles["Chest"]["recovery_threshold_hours"], 48.0)

        # Shoulders stays >= target across 7d, 6d, and 5d
        self.assertGreaterEqual(muscles["Shoulders"]["sets_by_days"]["6"], 8)
        self.assertGreaterEqual(muscles["Shoulders"]["sets_by_days"]["5"], 8)


if __name__ == "__main__":
    unittest.main()
