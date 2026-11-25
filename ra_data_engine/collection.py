"""Coordinate one user's RetroAchievements data collection."""

from dataclasses import dataclass

from ra_data_engine.api import RetroAchievementsClient
from ra_data_engine.database import get_rankings, save_collection, save_game_details


class CollectionError(Exception):
    """Raised when a collection step fails with a user-safe message."""


@dataclass(frozen=True)
class CollectionResult:
    """Data returned after a collection and its rankings are saved."""

    run_id: int
    profile: dict
    progress: dict
    rankings: dict[str, list[dict]]


def collect_user(username: str, client: RetroAchievementsClient) -> CollectionResult:
    """Fetch, persist, and rank one user's progress using the supplied API client."""
    try:
        profile = client.get_user_profile(username)
        progress = client.get_user_completion_progress(username)
        game_ids = [game["GameID"] for game in progress["Results"]]
        point_summaries = client.get_user_progress(username, game_ids)
    except Exception as error:
        raise CollectionError(str(error)) from None

    try:
        run_id = save_collection(username, profile, progress, point_summaries)
    except Exception:
        raise CollectionError(
            "Could not save collection to PostgreSQL. "
            "Check DATABASE_URL and database availability."
        ) from None

    try:
        candidate_rankings = get_rankings(run_id)
        game_details = {
            str(game["game_id"]): client.get_game_info_and_user_progress(
                username, game["game_id"]
            )
            for game in candidate_rankings["balanced_opportunities"]
        }
        save_game_details(run_id, game_details)
    except Exception:
        raise CollectionError(
            "The collection snapshot was saved, but detailed achievement data "
            "could not be collected or stored. Check API settings and database availability."
        ) from None

    try:
        rankings = get_rankings(run_id)
    except Exception:
        raise CollectionError(
            "Collection was saved, but SQL rankings could not be retrieved. "
            "Check DATABASE_URL and database availability."
        ) from None

    return CollectionResult(run_id, profile, progress, rankings)
