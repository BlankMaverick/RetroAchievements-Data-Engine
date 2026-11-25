"""Tests for local JSON persistence."""

import json
import tempfile
import unittest
from pathlib import Path

from ra_data_engine.storage import save_json


class SaveJsonTests(unittest.TestCase):
    def test_writes_readable_utf8_json_with_trailing_newline(self) -> None:
        payload = {"title": "Pokémon"}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profile.json"

            save_json(payload, output)

            contents = output.read_text(encoding="utf-8")
            self.assertTrue(contents.endswith("\n"))
            self.assertIn("Pokémon", contents)
            self.assertEqual(json.loads(contents), payload)


if __name__ == "__main__":
    unittest.main()
