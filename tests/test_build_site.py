"""Unit tests for the site build pipeline and data.json generation."""

import unittest
from unittest.mock import patch
import os
import json
import tempfile
from src.build_site import build, compute_build_id
from src.config import DEFAULT_WEEKLY_GOALS
from tests.mock_data import generate_mock_workouts

class TestBuildSite(unittest.TestCase):
    @patch("src.build_site.get_workouts")
    def test_build_generates_valid_json(self, mock_get_workouts):
        """Verifies that build() outputs valid data.json and meta.json files in isolated directory."""
        mock_get_workouts.return_value = generate_mock_workouts()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = build(output_dir=tmpdir)
            self.assertTrue(os.path.exists(output_path))

            with open(output_path, "r", encoding="utf-8") as f:
                raw_data = f.read()
            data = json.loads(raw_data)

            meta_path = os.path.join(tmpdir, "meta.json")
            self.assertTrue(os.path.exists(meta_path))
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)

            self.assertEqual(meta["build_id"], compute_build_id(raw_data))
            self.assertEqual(len(meta["build_id"]), 16)
            self.assertEqual(meta["generated_at"], data["generated_at"])

            # Validate schema keys
            self.assertIn("generated_at", data)
            self.assertIn("today_recommendation", data)
            self.assertIn("muscles", data)
            self.assertIn("recent_workouts", data)

            # Validate today's recommendation structure
            rec = data["today_recommendation"]
            self.assertIn("focus_muscles", rec)
            self.assertIn("headline", rec)
            self.assertIn("summary", rec)
            self.assertIsInstance(rec["focus_muscles"], list)

            # Validate muscles list
            self.assertEqual(len(data["muscles"]), len(DEFAULT_WEEKLY_GOALS))
            for m in data["muscles"]:
                self.assertIn("name", m)
                self.assertIn("recovery_status", m)
                self.assertIn(m["recovery_status"], ("fresh", "recovering", "resting"))
                self.assertIn("quota_done", m)
                self.assertIsInstance(m["quota_done"], bool)
                self.assertIn("volume_tier", m)
                self.assertIn(m["volume_tier"], ("priority", "nearly_done", "done"))
                self.assertIn("sets_7d", m)
                self.assertIn("deficit_7d", m)

    def test_compute_build_id_changes_when_payload_changes(self):
        """Ensures cache build_id deterministically invalidates when rebuilt content changes."""
        id_a = compute_build_id('{"generated_at": "2026-12-06 00:00 UTC"}')
        id_b = compute_build_id('{"generated_at": "2026-12-06 01:00 UTC"}')
        self.assertEqual(id_a, compute_build_id('{"generated_at": "2026-12-06 00:00 UTC"}'))
        self.assertNotEqual(id_a, id_b)

if __name__ == "__main__":
    unittest.main()
