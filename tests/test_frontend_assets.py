"""Tests for frontend assets, two-axis soreness/volume palette, and multi-window data contracts."""

import os
import re
import unittest
from datetime import datetime, timedelta, timezone

from src.analyzer import analyze_workouts
from src.config import DEFAULT_WEEKLY_GOALS

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_DIR = os.path.join(REPO_ROOT, "public")


class TestFrontendAssetsAndWindowContracts(unittest.TestCase):
    def _read_public_file(self, filename: str) -> str:
        path = os.path.join(PUBLIC_DIR, filename)
        self.assertTrue(os.path.exists(path), f"Missing public asset: {filename}")
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    def test_two_axis_soreness_and_volume_palette_in_css(self):
        """Verifies style.css unifies Body Map soreness hues, 70% mint shift, and /// hatch with progress bars."""
        css = self._read_public_file("style.css")

        self.assertEqual(css.count("{"), css.count("}"), "Unbalanced CSS braces in style.css")

        vars_found = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", css))

        # Axis 1: Soreness fills shared 1:1 between Body Map and Progress Bars
        self.assertEqual(vars_found.get("--fresh-priority-fill"), "#16a34a")
        self.assertEqual(vars_found.get("--fresh-nearly-fill"), "#86efac")
        self.assertEqual(vars_found.get("--fresh-done-fill"), "#34d399")
        self.assertEqual(vars_found.get("--recovering-fill"), "#f59e0b")
        self.assertEqual(vars_found.get("--resting-fill"), "#ef4444")
        self.assertNotEqual(vars_found.get("--fresh-priority-fill"), vars_found.get("--fresh-nearly-fill"))

        # Axis 2: Neutral track, 70% tick, and neutral slate completed card surface (no orphan blue or green clash)
        self.assertEqual(vars_found.get("--progress-track-bg"), "#e2e8f0")
        self.assertEqual(vars_found.get("--quota-done-surface"), "#f8fafc")
        self.assertEqual(vars_found.get("--quota-done-bg"), "#f1f5f9")
        self.assertEqual(vars_found.get("--quota-done-text"), "#334155")
        self.assertEqual(vars_found.get("--quota-done-border"), "#cbd5e1")
        self.assertNotIn("--volume-fill", vars_found)
        self.assertNotIn("--quota-done-fill", vars_found)

        # Required unified card, badge, 70% tick, soreness bar, hatch, and compact rules exist
        for selector in (
            ".muscle-card.quota-done",
            ".muscle-card.quota-done .sets-count-val",
            ".muscle-card.quota-done .sets-done",
            ".muscle-card-compact-progress",
            ".progress-bar-bg::after",
            ".progress-bar-bg.progress-bar-compact",
            ".badge-status.fresh",
            ".badge-status.recovering",
            ".badge-status.resting",
            ".badge-quota",
            ".progress-bar-fill",
            ".progress-bar-fill.has-progress",
            ".progress-bar-fill.soreness-fresh.tier-priority",
            ".progress-bar-fill.soreness-fresh.tier-nearly_done",
            ".progress-bar-fill.soreness-fresh.tier-done",
            ".progress-bar-fill.soreness-recovering",
            ".progress-bar-fill.soreness-resting",
            ".progress-bar-fill.quota-done",
            ".body-muscle-hatch",
            ".legend-swatch.quota-hatched",
        ):
            self.assertIn(selector, css)

        # 70% milestone tick, right-aligned status labels, and diagonal hatch geometry on progress bars
        self.assertIn("left: 70%;", css)
        sets_target_block = css[css.index(".sets-target {"):]
        self.assertIn("text-align: right;", sets_target_block[:140])
        done_bar_block = css[css.index(".progress-bar-fill.quota-done"):]
        self.assertIn("repeating-linear-gradient(", done_bar_block[:220])

        # Ensure compact bar rule cannot be overridden by base .progress-bar-bg source order
        self.assertGreater(
            css.index(".progress-bar-bg.progress-bar-compact"),
            css.index(".progress-bar-bg {"),
        )

    def test_app_js_two_axis_per_window_evaluation_and_compact_cues(self):
        """Verifies app.js evaluates soreness and quota independently across windows and sorts properly."""
        js = self._read_public_file("app.js")

        self.assertIn("function evaluateMuscleForWindow(", js)
        self.assertIn("function sortEvaluatedMuscles(", js)
        self.assertIn("function getSetsForWindow(", js)
        self.assertIn("function buildProgressFillClass(", js)
        self.assertIn("function formatProgressLabels(", js)
        self.assertIn("NEARLY_DONE_PROGRESS_RATIO", js)
        self.assertIn("quotaDone", js)
        self.assertIn("volumeTier", js)
        self.assertIn("extraSets", js)
        self.assertIn("recoveryStatus", js)
        self.assertIn("has-progress", js)
        self.assertIn("left${pctSuffix}", js)
        self.assertIn("muscle-card-compact-progress", js)
        self.assertIn("progress-bar-compact", js)
        self.assertIn("badge-status ${recoveryStatus}", js)

    def test_cache_busting_and_service_worker_shell_version(self):
        """Verifies index.html asset version tags and sw.js shell cache identifier are bumped in sync."""
        html = self._read_public_file("index.html")
        sw = self._read_public_file("sw.js")

        css_ver = re.search(r'href="style\.css\?v=(\d+)"', html)
        body_map_ver = re.search(r'src="body_map\.js\?v=(\d+)"', html)
        js_ver = re.search(r'src="app\.js\?v=(\d+)"', html)
        self.assertIsNotNone(css_ver, "style.css version query missing in index.html")
        self.assertIsNotNone(body_map_ver, "body_map.js version query missing in index.html")
        self.assertIsNotNone(js_ver, "app.js version query missing in index.html")
        self.assertEqual(css_ver.group(1), js_ver.group(1))
        self.assertEqual(css_ver.group(1), body_map_ver.group(1))
        self.assertGreaterEqual(int(css_ver.group(1)), 7)

        sw_cache = re.search(r'const SHELL_CACHE = "pt-shell-v(\d+)";', sw)
        self.assertIsNotNone(sw_cache, "SHELL_CACHE version missing in sw.js")
        self.assertGreaterEqual(int(sw_cache.group(1)), 5)
        self.assertIn('"./body_map.js"', sw)

    def test_body_map_covers_all_configured_muscles_and_renders_quota_hatch(self):
        """Verifies body_map.js covers 100% of DEFAULT_WEEKLY_GOALS and encodes soreness + diagonal hatch."""
        body_map_js = self._read_public_file("body_map.js")
        html = self._read_public_file("index.html")
        css = self._read_public_file("style.css")
        app_js = self._read_public_file("app.js")

        front_idx = body_map_js.index("front: {")
        back_idx = body_map_js.index("back: {")
        render_idx = body_map_js.index("function renderBodyMap(")

        front_block = body_map_js[front_idx:back_idx]
        back_block = body_map_js[back_idx:render_idx]

        front_muscles = set(re.findall(r'name:\s*"([^"]+)"', front_block))
        back_muscles = set(re.findall(r'name:\s*"([^"]+)"', back_block))

        self.assertGreaterEqual(len(front_muscles), 6)
        self.assertGreaterEqual(len(back_muscles), 6)

        all_mapped = front_muscles | back_muscles
        configured = set(DEFAULT_WEEKLY_GOALS.keys())
        self.assertEqual(
            all_mapped,
            configured,
            f"Mismatch between SVG body map muscles {all_mapped} and config {configured}",
        )
        self.assertIn("Upper Chest", front_muscles)
        self.assertIn("Mid / Lower Chest", front_muscles)
        self.assertNotIn("Chest", all_mapped)
        self.assertIn("Front Delts", front_muscles)
        self.assertIn("Side Delts", front_muscles)
        self.assertIn("Rear Delts", back_muscles)
        self.assertIn("Side Delts", back_muscles)
        self.assertNotIn("Shoulders", all_mapped)
        self.assertIn("Abs", front_muscles)
        self.assertIn("Obliques", front_muscles)
        self.assertIn("Upper / Mid Back", back_muscles)
        self.assertIn("Lower Back", back_muscles)

        # Front/Back toggle, two-axis legend, and modal quota badge exist in index.html
        self.assertIn('id="body-view-toggles"', html)
        self.assertIn('data-view="front"', html)
        self.assertIn('data-view="back"', html)
        self.assertIn('id="body-map-stage"', html)
        self.assertIn('id="muscle-modal-overlay"', html)
        self.assertIn('id="modal-muscle-quota-badge"', html)
        self.assertIn('id="modal-exercise-list"', html)
        self.assertIn("legend-swatch quota-hatched", html)

        # SVG diagonal hatch pattern and two-axis data attributes in body_map.js
        self.assertIn("pt-quota-hatch-", body_map_js)
        self.assertIn("patternTransform", body_map_js)
        self.assertIn("body-muscle-hatch", body_map_js)
        self.assertIn("data-soreness", body_map_js)
        self.assertIn("data-volume-tier", body_map_js)
        self.assertIn("data-quota-done", body_map_js)

        # Ensure hatch pattern stripe is centered inside [0, width] so SVG pattern bounds do not clip half the stroke
        pat_w_match = re.search(r'width:\s*"([0-9.]+)"', body_map_js)
        line_x_match = re.search(r'x1:\s*"([0-9.]+)".*?x2:\s*"([0-9.]+)".*?"stroke-width":\s*"([0-9.]+)"', body_map_js, re.S)
        self.assertIsNotNone(pat_w_match, "Hatch pattern width missing in body_map.js")
        self.assertIsNotNone(line_x_match, "Hatch line geometry missing in body_map.js")
        pat_w = float(pat_w_match.group(1))
        x1, x2, sw_val = float(line_x_match.group(1)), float(line_x_match.group(2)), float(line_x_match.group(3))
        self.assertEqual(x1, x2)
        self.assertGreaterEqual(x1 - sw_val / 2.0, 0.0, "Hatch line left edge clipped by pattern tile boundary")
        self.assertLessEqual(x1 + sw_val / 2.0, pat_w, "Hatch line right edge clipped by pattern tile boundary")

        # Soreness + fresh volume-tier fill selectors exist in style.css
        for selector in (
            ".body-muscle-group.soreness-fresh.tier-priority .body-muscle-path",
            ".body-muscle-group.soreness-fresh.tier-nearly_done .body-muscle-path",
            ".body-muscle-group.soreness-fresh.tier-done .body-muscle-path",
            ".body-muscle-group.soreness-recovering .body-muscle-path",
            ".body-muscle-group.soreness-resting .body-muscle-path",
        ):
            self.assertIn(selector, css)

        # SVG uses role="group" (not role="img") so interactive muscle buttons remain exposed to ARIA
        self.assertIn('role: "group"', body_map_js)
        self.assertNotIn('role: "img"', body_map_js)

        # Modal, window-aware rest labels, focus restore & clickable Hevy links exist in app.js
        self.assertIn("function openMuscleModal(", app_js)
        self.assertIn("function formatRestLabelForWindow(", app_js)
        self.assertIn("lastModalTriggerEl", app_js)
        self.assertIn("ex.windows_days", app_js)
        self.assertIn("function getHevyWorkoutUrl(", app_js)
        self.assertIn("https://hevy.com/workout/", app_js)
        self.assertIn("workout-item-link", app_js)
        self.assertIn("modal-exercise-link", app_js)

        # Visible focus rings on interactive elements
        self.assertIn("outline: 2px solid var(--primary);", css)

    def test_body_map_mobile_swipe_carousel_markup_css_and_sync(self):
        """Verifies Front/Back body map is rendered as a mobile scroll-snap carousel synced with toggles."""
        html = self._read_public_file("index.html")
        css = self._read_public_file("style.css")
        app_js = self._read_public_file("app.js")

        # Carousel track, both slides, and pagination dots in index.html
        self.assertIn('id="body-map-track"', html)
        self.assertIn('class="body-map-slide" data-view="front"', html)
        self.assertIn('class="body-map-slide" data-view="back"', html)
        self.assertIn('id="body-map-dots"', html)
        self.assertIn('class="body-map-dot active" data-view="front"', html)
        self.assertIn('class="body-map-dot" data-view="back"', html)

        # Native touch scroll-snap CSS rules & scrollbar suppression
        for rule_token in (
            ".body-map-track",
            "scroll-snap-type: x mandatory;",
            "overscroll-behavior-x: contain;",
            ".body-map-track::-webkit-scrollbar",
            ".body-map-slide",
            "scroll-snap-align: center;",
            "scroll-snap-stop: always;",
            ".body-map-dots",
            ".body-map-dot::after",
            ".body-map-dot.active",
        ):
            self.assertIn(rule_token, css)

        # Bidirectional JS sync, off-screen slide accessibility, and mid-swipe live-refresh guard
        for js_token in (
            "function ensureBodyMapCarousel(",
            "function bindBodyMapCarousel(",
            "function scrollBodyTrackToView(",
            "function syncBodySlideAccessibility(",
            "function setBodyView(",
            "isBodyTrackTouching",
            "evt.touches.length > 0",
            "programmaticScrollTarget",
            "lastBodyTrackWidth",
        ):
            self.assertIn(js_token, app_js)

    def test_analyzer_decouples_soreness_from_quota_across_7d_6d_5d_windows(self):
        """
        Ensures muscles with 7d quota_done=True preserve their true biological recovery_status
        (fresh, recovering, resting) and exact hours_since_last for 6d/5d window re-evaluation.
        """
        now = datetime(2026, 12, 16, 18, 0, 0, tzinfo=timezone.utc)
        goals = {
            "Lats": 10,
            "Mid / Lower Chest": 10,
            "Front Delts": 8,
        }
        thresholds = {
            "Lats": 48.0,
            "Mid / Lower Chest": 48.0,
            "Front Delts": 24.0,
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
            # 60h ago: 4 sets Lats -> 7d total = 10 (quota_done=True, 60h >= 48h -> fresh)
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
            # 12h ago: 4 sets Mid / Lower Chest -> 7d total = 10 (quota_done=True, 12h < 24h -> resting!)
            # Also 8 sets Overhead Press (Front Delts) -> 7d/6d/5d total = 8 (quota_done=True, 12h >= 12h -> recovering!)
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

        # All 3 hit 7d target -> quota_done=True, while biological soreness stays truthful!
        self.assertTrue(muscles["Lats"]["quota_done"])
        self.assertTrue(muscles["Mid / Lower Chest"]["quota_done"])
        self.assertTrue(muscles["Front Delts"]["quota_done"])

        self.assertEqual(muscles["Lats"]["recovery_status"], "fresh")
        self.assertEqual(muscles["Mid / Lower Chest"]["recovery_status"], "resting")
        self.assertEqual(muscles["Front Delts"]["recovery_status"], "recovering")

        self.assertEqual(muscles["Lats"]["sets_by_days"], {"7": 10, "6": 4, "5": 4})
        self.assertEqual(muscles["Lats"]["hours_since_last"], 60.0)
        self.assertEqual(muscles["Mid / Lower Chest"]["sets_by_days"], {"7": 10, "6": 4, "5": 4})
        self.assertEqual(muscles["Mid / Lower Chest"]["hours_since_last"], 12.0)
        self.assertGreaterEqual(muscles["Front Delts"]["sets_by_days"]["5"], 8)

    def test_workflow_uses_manual_dispatch_without_scheduled_cron(self):
        """Verifies sync-and-deploy.yml triggers on workflow_dispatch/push/PR without scheduled cron."""
        wf_path = os.path.join(REPO_ROOT, ".github", "workflows", "sync-and-deploy.yml")
        self.assertTrue(os.path.exists(wf_path), "Missing .github/workflows/sync-and-deploy.yml")
        with open(wf_path, "r", encoding="utf-8") as f:
            wf = f.read()

        self.assertIn("workflow_dispatch:", wf)
        self.assertIn("push:", wf)
        self.assertIn("pull_request:", wf)
        self.assertNotIn("schedule:", wf)
        self.assertNotIn("cron:", wf)

    def test_app_js_computes_live_elapsed_recovery_and_window_aging(self):
        """Verifies app.js includes live client-side timestamp aging helpers between manual syncs."""
        js = self._read_public_file("app.js")

        for symbol in (
            "function parseTimestampMs(",
            "function getElapsedHoursSinceBuild(",
            "function getLiveItemHoursAgo(",
            "function getLiveMuscleHoursSinceLast(",
            "function computeLiveRecommendation(",
            "generated_at_iso",
            "visibilitychange",
        ):
            self.assertIn(symbol, js)


if __name__ == "__main__":
    unittest.main()
