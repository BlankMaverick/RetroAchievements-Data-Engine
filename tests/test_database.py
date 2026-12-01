"""Tests for PostgreSQL persistence mappings using mocked connections."""

import os
import unittest
from unittest.mock import MagicMock, call, patch

from ra_data_engine import database


class DatabasePersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.connection = MagicMock()
        self.cursor = MagicMock()
        self.connection.__enter__.return_value = self.connection
        self.connection.cursor.return_value.__enter__.return_value = self.cursor

    @patch("ra_data_engine.database.psycopg.connect")
    def test_save_collection_persists_run_raw_responses_and_normalized_rows(
        self, connect: MagicMock
    ) -> None:
        connect.return_value = self.connection
        self.cursor.fetchone.return_value = (42,)
        profile = {"User": "Example"}
        progress = {
            "Results": [
                {
                    "GameID": 7,
                    "Title": "Game",
                    "ConsoleID": 2,
                    "ConsoleName": "Console",
                    "MaxPossible": 10,
                    "NumAwarded": 4,
                    "NumAwardedHardcore": 3,
                    "MostRecentAwardedDate": "2025-01-02T03:04:05Z",
                }
            ]
        }
        summaries = {"7": {"PossibleScore": 100, "ScoreAchieved": 40}}

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/db"}):
            run_id = database.save_collection("Example", profile, progress, summaries)

        self.assertEqual(run_id, 42)
        connect.assert_called_once_with(
            "postgresql://test/db",
            connect_timeout=database.DATABASE_CONNECT_TIMEOUT,
        )
        statements = [call.args[0] for call in self.cursor.execute.call_args_list]
        bulk_calls = {
            call.args[0]: call.args[1]
            for call in self.cursor.executemany.call_args_list
        }
        run_insert = next(
            call for call in self.cursor.execute.call_args_list
            if "INSERT INTO collection_runs" in call.args[0]
        )
        self.assertTrue(any("INSERT INTO raw_api_responses" in sql for sql in statements))
        self.assertEqual(run_insert.args[1][0], "Example")
        self.assertEqual(run_insert.args[1][1].obj, profile)
        games_rows = next(rows for sql, rows in bulk_calls.items() if "INSERT INTO games" in sql)
        progress_rows = next(rows for sql, rows in bulk_calls.items() if "INSERT INTO game_progress" in sql)
        points_rows = next(rows for sql, rows in bulk_calls.items() if "INSERT INTO game_point_progress" in sql)
        self.assertEqual(games_rows, [(7, "Game", 2, "Console")])
        self.assertEqual(progress_rows, [
            (42, 7, 10, 4, 3, database.datetime.fromisoformat("2025-01-02T03:04:05+00:00"))
        ])
        self.assertEqual(points_rows, [(42, 7, 100, 40)])

    @patch("ra_data_engine.database.psycopg.connect")
    def test_save_game_details_maps_achievement_and_raw_response(
        self, connect: MagicMock
    ) -> None:
        connect.return_value = self.connection
        details = {
            "9": {
                "NumDistinctPlayersCasual": 100,
                "Achievements": {
                    "11": {
                        "Title": "First",
                        "Points": 5,
                        "NumAwarded": 80,
                        "DateEarned": "2025-02-03T04:05:06Z",
                        "DateEarnedHardcore": None,
                    }
                },
            }
        }

        database.save_game_details(42, details)

        statements = [call.args[0] for call in self.cursor.execute.call_args_list]
        self.assertTrue(any("INSERT INTO raw_api_responses" in sql for sql in statements))
        achievement_call = next(
            call for call in self.cursor.execute.call_args_list
            if "INSERT INTO achievement_progress" in call.args[0]
        )
        values = achievement_call.args[1]
        self.assertEqual(values[:7], (42, 9, 11, "First", 5, 80, 100))
        self.assertEqual(values[7], database.datetime.fromisoformat("2025-02-03T04:05:06+00:00"))
        self.assertIsNone(values[8])

    @patch("ra_data_engine.database.psycopg.connect")
    def test_get_rankings_executes_each_query_for_requested_run(
        self, connect: MagicMock
    ) -> None:
        connect.return_value = self.connection
        self.cursor.fetchall.return_value = []

        rankings = database.get_rankings(42)

        self.assertEqual(set(rankings), set(database.ANALYSIS_QUERIES))
        self.assertEqual(len(self.cursor.execute.call_args_list), len(database.ANALYSIS_QUERIES))
        self.assertTrue(
            all(call.args[1] == (42,) for call in self.cursor.execute.call_args_list)
        )

    def test_parse_timestamp_accepts_z_and_empty_values(self) -> None:
        self.assertEqual(
            database._parse_timestamp("2025-01-02T03:04:05Z"),
            database.datetime.fromisoformat("2025-01-02T03:04:05+00:00"),
        )
        self.assertIsNone(database._parse_timestamp(None))
        self.assertIsNone(database._parse_timestamp(""))


if __name__ == "__main__":
    unittest.main()
