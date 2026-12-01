"""Coordinate one user's RetroAchievements data collection."""

import logging
import time
from dataclasses import dataclass

from ra_data_engine.api import RetroAchievementsClient
from ra_data_engine.database import get_rankings, save_collection, save_game_details


logger = logging.getLogger("uvicorn.error")


class CollectionError(Exception):
    """Raised when a collection step fails with a user-safe message."""


@dataclass(frozen=True)
class CollectionResult:
    """Data returned after a collection and its rankings are saved."""

    run_id: int
    profile: dict
    progress: dict
    rankings: dict[str, list[dict]]


def collect_user(
    username: str,
    client: RetroAchievementsClient,
    *,
    include_game_details: bool = True,
    include_rankings: bool = True,
) -> CollectionResult:
    """Fetch, persist, and rank one user's progress using the supplied API client."""
    collection_started = time.monotonic()
    stage_started = collection_started
    try:
        profile = client.get_user_profile(username)
        logger.info("Profile request completed in %.1fs", time.monotonic() - stage_started)
        stage_started = time.monotonic()
        progress = client.get_user_completion_progress(username)
        logger.info(
            "Completion progress fetched for %d games in %.1fs",
            len(progress["Results"]),
            time.monotonic() - stage_started,
        )
        game_ids = [game["GameID"] for game in progress["Results"]]
        stage_started = time.monotonic()
        point_summaries = client.get_user_progress(username, game_ids)
        logger.info(
            "Point summaries fetched for %d games in %.1fs",
            len(point_summaries),
            time.monotonic() - stage_started,
        )
    except Exception as error:
        raise CollectionError(str(error)) from None

    stage_started = time.monotonic()
    try:
        run_id = save_collection(username, profile, progress, point_summaries)
        logger.info(
            "Collection snapshot saved for %d games in %.1fs (run %d)",
            len(progress["Results"]),
            time.monotonic() - stage_started,
            run_id,
        )
    except Exception:
        raise CollectionError(
            "Could not save collection to PostgreSQL. "
            "Check DATABASE_URL and database availability."
        ) from None

    if not include_rankings:
        logger.info(
            "Web collection completed in %.1fs", time.monotonic() - collection_started
        )
        return CollectionResult(run_id, profile, progress, {})

    stage_started = time.monotonic()
    try:
        rankings = get_rankings(run_id)
        logger.info("SQL rankings completed in %.1fs", time.monotonic() - stage_started)
    except Exception:
        raise CollectionError(
            "Collection was saved, but SQL rankings could not be retrieved. "
            "Check DATABASE_URL and database availability."
        ) from None

    if include_game_details:
        stage_started = time.monotonic()
        try:
            game_details = {
                str(game["game_id"]): client.get_game_info_and_user_progress(
                    username, game["game_id"]
                )
                for game in rankings["balanced_opportunities"]
            }
            save_game_details(run_id, game_details)
            rankings = get_rankings(run_id)
            logger.info(
                "Game detail enrichment completed in %.1fs",
                time.monotonic() - stage_started,
            )
        except Exception:
            raise CollectionError(
                "The collection snapshot was saved, but detailed achievement data "
                "could not be collected or stored. Check API settings and database availability."
            ) from None

    return CollectionResult(run_id, profile, progress, rankings)
