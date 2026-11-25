"""Tests for the reusable collection workflow."""

import unittest
from unittest.mock import Mock, call, patch

from ra_data_engine.collection import CollectionError, collect_user


class CollectUserTests(unittest.TestCase):
    @patch("ra_data_engine.collection.save_game_details")
    @patch("ra_data_engine.collection.get_rankings")
    @patch("ra_data_engine.collection.save_collection", return_value=42)
    def test_collect_user_runs_pipeline_and_returns_data(
        self,
        save_collection: Mock,
        get_rankings: Mock,
        save_game_details: Mock,
    ) -> None:
        client = Mock()
        profile = {"User": "Example"}
        progress = {"Results": [{"GameID": 7}]}
        point_summaries = {"7": {"PossibleScore": 100}}
        candidate_rankings = {"balanced_opportunities": [{"game_id": 7}]}
        final_rankings = {"balanced_opportunities": [{"game_id": 7}], "closest_to_completion": []}
        client.get_user_profile.return_value = profile
        client.get_user_completion_progress.return_value = progress
        client.get_user_progress.return_value = point_summaries
        client.get_game_info_and_user_progress.return_value = {"Achievements": {}}
        get_rankings.side_effect = [candidate_rankings, final_rankings]

        result = collect_user("Example", client)

        self.assertEqual(result.run_id, 42)
        self.assertEqual(result.profile, profile)
        self.assertEqual(result.progress, progress)
        self.assertEqual(result.rankings, final_rankings)
        save_collection.assert_called_once_with("Example", profile, progress, point_summaries)
        self.assertEqual(get_rankings.call_args_list, [call(42), call(42)])
        client.get_game_info_and_user_progress.assert_called_once_with("Example", 7)
        save_game_details.assert_called_once_with(
            42, {"7": {"Achievements": {}}}
        )

    def test_api_error_is_exposed_as_collection_error(self) -> None:
        client = Mock()
        client.get_user_profile.side_effect = RuntimeError("API unavailable")

        with self.assertRaisesRegex(CollectionError, "API unavailable"):
            collect_user("Example", client)

    @patch("ra_data_engine.collection.save_collection", side_effect=RuntimeError("secret DB details"))
    def test_database_error_is_wrapped_without_leaking_driver_details(
        self, save_collection: Mock
    ) -> None:
        client = Mock()
        client.get_user_profile.return_value = {"User": "Example"}
        client.get_user_completion_progress.return_value = {"Results": []}
        client.get_user_progress.return_value = {}

        with self.assertRaisesRegex(CollectionError, "Could not save collection") as error:
            collect_user("Example", client)

        self.assertNotIn("secret DB details", str(error.exception))
        client.get_game_info_and_user_progress.assert_not_called()


if __name__ == "__main__":
    unittest.main()
