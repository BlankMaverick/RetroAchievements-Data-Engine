"""Tests for collection orchestration and output safety."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from ra_data_engine.collection import CollectionError


class MainTests(unittest.TestCase):
    def test_database_failure_preserves_existing_json_exports(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile_path = root / "user_profile.json"
            progress_path = root / "user_completion_progress.json"
            profile_path.write_text("existing profile\n", encoding="utf-8")
            progress_path.write_text("existing progress\n", encoding="utf-8")

            with (
                patch.dict(os.environ, {"RA_API_KEY": "test-key"}),
                patch("main.RetroAchievementsClient") as client_class,
                patch(
                    "main.collect_user",
                    side_effect=CollectionError("Could not save collection to PostgreSQL."),
                ),
                patch("main.save_json") as save_json,
                patch("pathlib.Path.cwd", return_value=root),
            ):
                with self.assertRaisesRegex(SystemExit, "Could not save collection"):
                    main.main()

            client_class.assert_called_once_with("test-key")
            save_json.assert_not_called()
            self.assertEqual(profile_path.read_text(encoding="utf-8"), "existing profile\n")
            self.assertEqual(progress_path.read_text(encoding="utf-8"), "existing progress\n")

    def test_missing_api_key_stops_before_creating_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                patch.dict(os.environ, {}, clear=True),
                patch("main.load_environment"),
                patch("pathlib.Path.cwd", return_value=root),
                patch("main.RetroAchievementsClient") as client_class,
            ):
                with self.assertRaisesRegex(SystemExit, "RA_API_KEY"):
                    main.main()

            client_class.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
