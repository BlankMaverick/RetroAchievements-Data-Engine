"""Tests for profile data returned to the React application."""

import unittest
from unittest.mock import Mock, patch

from ra_data_engine.web_data import get_latest_profile_view


class LatestProfileViewTests(unittest.TestCase):
    @patch("ra_data_engine.web_data.psycopg.connect")
    def test_includes_identity_details_from_saved_profile_json(self, connect: Mock) -> None:
        connection = connect.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = {
            "run_id": 7,
            "username": "PlayerOne",
            "collected_at": "2026-11-25T10:30:00Z",
            "profile": {
                "User": "PlayerOne",
                "UserPic": "/UserPic/PlayerOne.png",
                "MemberSince": "2021-04-03",
                "Motto": "Ready!",
                "TotalPoints": 1234,
                "TotalTruePoints": 1456,
            },
        }
        cursor.fetchall.return_value = []

        result = get_latest_profile_view("PlayerOne")

        self.assertEqual(result["player_profile"], {
            "username": "PlayerOne",
            "avatar_path": "/UserPic/PlayerOne.png",
            "member_since": "2021-04-03",
            "motto": "Ready!",
            "total_points": 1234,
            "total_true_points": 1456,
        })
        self.assertIn("profile", cursor.execute.call_args_list[0].args[0])


if __name__ == "__main__":
    unittest.main()
