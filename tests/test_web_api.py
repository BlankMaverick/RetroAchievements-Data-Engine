"""Tests for the lightweight account search route."""

import unittest
from unittest.mock import Mock, patch

import requests

from ra_data_engine.api import RetroAchievementsUserNotFoundError
from web_api import search_profiles


class ProfileSearchRouteTests(unittest.TestCase):
    @patch("web_api.collect_user")
    @patch("web_api.requests.get")
    def test_search_returns_candidates_without_collecting_progress(
        self, get: Mock, collect_user: Mock
    ) -> None:
        get.return_value.json.return_value = {
            "results": {
                "users": [
                    {
                        "displayName": "PlayerOne",
                        "avatarUrl": "https://example.test/avatar.png",
                        "motto": "Ready!",
                        "points": 1234,
                    },
                    {"displayName": "PlayerTwo", "avatarUrl": "/avatar2.png"},
                ]
            }
        }

        result = search_profiles("Player")

        self.assertEqual(
            [candidate.username for candidate in result.candidates],
            ["PlayerOne", "PlayerTwo"],
        )
        self.assertEqual(result.candidates[0].total_points, 1234)
        self.assertEqual(result.candidates[1].avatar_path, "/avatar2.png")
        get.assert_called_once_with(
            "https://retroachievements.org/api/search",
            params={"q": "Player", "scope": "users"},
            headers={"Accept": "application/json"},
            timeout=10,
        )
        collect_user.assert_not_called()

    @patch("web_api.collect_user")
    @patch("web_api.RetroAchievementsClient.get_user_profile")
    @patch("web_api.requests.get")
    def test_blocked_search_falls_back_to_exact_profile_lookup(
        self, get: Mock, get_user_profile: Mock, collect_user: Mock
    ) -> None:
        response = requests.Response()
        response.status_code = 403
        get.return_value.raise_for_status.side_effect = requests.exceptions.HTTPError(
            response=response
        )
        get_user_profile.return_value = {
            "User": "PlayerOne",
            "UserPic": "/UserPic/PlayerOne.png",
            "TotalPoints": 1234,
        }

        with patch.dict("os.environ", {"RA_API_KEY": "test-key"}):
            result = search_profiles("PlayerOne")

        self.assertEqual([item.username for item in result.candidates], ["PlayerOne"])
        self.assertIn("exact username match only", result.warning)
        get_user_profile.assert_called_once_with("PlayerOne")
        collect_user.assert_not_called()

    @patch("web_api.collect_user")
    @patch("web_api.RetroAchievementsClient.get_user_profile")
    @patch("web_api.requests.get")
    def test_blocked_partial_search_explains_exact_username_limit(
        self, get: Mock, get_user_profile: Mock, collect_user: Mock
    ) -> None:
        response = requests.Response()
        response.status_code = 403
        get.return_value.raise_for_status.side_effect = requests.exceptions.HTTPError(
            response=response
        )
        get_user_profile.side_effect = RetroAchievementsUserNotFoundError("not found")

        with patch.dict("os.environ", {"RA_API_KEY": "test-key"}):
            result = search_profiles("Player")

        self.assertEqual(result.candidates, [])
        self.assertIn("exact username", result.warning)
        collect_user.assert_not_called()

    @patch("web_api.collect_user")
    @patch("web_api.RetroAchievementsClient.get_user_profile")
    @patch("web_api.requests.get")
    def test_search_connection_failure_also_uses_exact_lookup_fallback(
        self, get: Mock, get_user_profile: Mock, collect_user: Mock
    ) -> None:
        get.side_effect = requests.exceptions.ConnectionError("network unavailable")
        get_user_profile.return_value = {"User": "PlayerOne", "TotalPoints": 1234}

        with patch.dict("os.environ", {"RA_API_KEY": "test-key"}):
            result = search_profiles("PlayerOne")

        self.assertEqual([item.username for item in result.candidates], ["PlayerOne"])
        self.assertIn("exact username match only", result.warning)
        collect_user.assert_not_called()


if __name__ == "__main__":
    unittest.main()
