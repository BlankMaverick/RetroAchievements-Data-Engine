"""Tests for the RetroAchievements API client without network access."""

import unittest
from unittest.mock import Mock, call, patch

import requests

from ra_data_engine.api import (
    RetroAchievementsAPIError,
    RetroAchievementsClient,
    RetroAchievementsUserNotFoundError,
)


class RetroAchievementsClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = RetroAchievementsClient("test-key")

    @patch("ra_data_engine.api.requests.get")
    def test_get_user_profile_sends_authentication_and_timeout(self, get: Mock) -> None:
        get.return_value.json.return_value = {"User": "Example"}

        result = self.client.get_user_profile("Example")

        self.assertEqual(result, {"User": "Example"})
        get.assert_called_once_with(
            "https://retroachievements.org/API/API_GetUserProfile.php",
            params={"u": "Example", "y": "test-key"},
            timeout=10,
        )

    @patch("ra_data_engine.api.requests.get")
    def test_completion_progress_fetches_all_pages(self, get: Mock) -> None:
        get.return_value.json.side_effect = [
            {"Total": 501, "Results": [{"GameID": index} for index in range(500)]},
            {"Total": 501, "Results": [{"GameID": 500}]},
        ]

        result = self.client.get_user_completion_progress("Example")

        self.assertEqual(result["Total"], 501)
        self.assertEqual(len(result["Results"]), 501)
        self.assertEqual(get.call_args_list, [
            call(
                "https://retroachievements.org/API/API_GetUserCompletionProgress.php",
                params={"u": "Example", "c": "500", "o": "0", "y": "test-key"},
                timeout=10,
            ),
            call(
                "https://retroachievements.org/API/API_GetUserCompletionProgress.php",
                params={"u": "Example", "c": "500", "o": "500", "y": "test-key"},
                timeout=10,
            ),
        ])

    @patch("ra_data_engine.api.requests.get")
    def test_user_progress_splits_game_ids_into_batches(self, get: Mock) -> None:
        get.return_value.json.side_effect = [
            {str(index): {"ScoreAchieved": index} for index in range(100)},
            {"100": {"ScoreAchieved": 100}},
        ]

        result = self.client.get_user_progress("Example", list(range(101)))

        self.assertEqual(len(result), 101)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].kwargs["params"]["i"], ",".join(map(str, range(100))))
        self.assertEqual(get.call_args_list[1].kwargs["params"]["i"], "100")

    @patch("ra_data_engine.api.requests.get")
    def test_rejects_non_object_profile(self, get: Mock) -> None:
        get.return_value.json.return_value = []

        with self.assertRaisesRegex(RetroAchievementsAPIError, "profile response"):
            self.client.get_user_profile("Example")

    @patch("ra_data_engine.api.requests.get")
    def test_profile_error_response_becomes_clear_exact_username_error(
        self, get: Mock
    ) -> None:
        get.return_value.json.return_value = {"Error": "User not found"}

        with self.assertRaisesRegex(
            RetroAchievementsUserNotFoundError, "exact username"
        ):
            self.client.get_user_profile("Typo")

    @patch("ra_data_engine.api.requests.get")
    def test_authentication_http_error_is_explained_without_request_details(
        self, get: Mock
    ) -> None:
        response = requests.Response()
        response.status_code = 401
        get.return_value.raise_for_status.side_effect = requests.exceptions.HTTPError(
            response=response
        )

        with self.assertRaisesRegex(
            RetroAchievementsAPIError, "rejected the API key"
        ) as error:
            self.client.get_user_profile("Example")

        self.assertNotIn("test-key", str(error.exception))

    @patch("ra_data_engine.api.requests.get")
    def test_rejects_malformed_json_without_exposing_request_details(self, get: Mock) -> None:
        response = get.return_value
        response.json.side_effect = requests.exceptions.JSONDecodeError("bad", "secret", 0)

        with self.assertRaisesRegex(RetroAchievementsAPIError, "not valid JSON") as error:
            self.client.get_user_profile("Example")

        self.assertNotIn("test-key", str(error.exception))

    @patch("ra_data_engine.api.requests.get")
    def test_rejects_invalid_completion_progress_shape(self, get: Mock) -> None:
        get.return_value.json.return_value = {"Total": "1", "Results": []}

        with self.assertRaisesRegex(RetroAchievementsAPIError, "missing expected fields"):
            self.client.get_user_completion_progress("Example")

    @patch("ra_data_engine.api.requests.get")
    def test_hides_request_exception_details(self, get: Mock) -> None:
        get.side_effect = requests.exceptions.Timeout("secret-key in URL")

        with self.assertRaisesRegex(RetroAchievementsAPIError, "Could not retrieve data") as error:
            self.client.get_user_profile("Example")

        self.assertNotIn("secret-key", str(error.exception))

    @patch("ra_data_engine.api.requests.get")
    def test_rejects_game_response_missing_achievements(self, get: Mock) -> None:
        get.return_value.json.return_value = {"Title": "Example game"}

        with self.assertRaisesRegex(RetroAchievementsAPIError, "missing achievement details"):
            self.client.get_game_info_and_user_progress("Example", 1)


if __name__ == "__main__":
    unittest.main()
