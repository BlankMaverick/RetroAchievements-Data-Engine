"""JSON API for the React profile browser."""

import os
from datetime import datetime

import psycopg
import requests
from fastapi import FastAPI, HTTPException, Path, Query
from pydantic import BaseModel

from ra_data_engine.api import (
    RetroAchievementsAPIError,
    RetroAchievementsClient,
    RetroAchievementsUserNotFoundError,
)
from ra_data_engine.collection import CollectionError, collect_user
from ra_data_engine.config import load_environment
from ra_data_engine.web_data import get_latest_profile_view

load_environment()


class RankedGame(BaseModel):
    """A game in the closest-to-completion ranking."""

    game_id: int
    title: str
    num_awarded: int
    remaining_achievements: int
    completion_percent: float


class ProfileCandidate(BaseModel):
    """Minimal identity details shown before collecting a new profile."""

    username: str
    avatar_path: str | None = None
    member_since: str | None = None
    motto: str | None = None
    total_points: int | None = None
    total_true_points: int | None = None


class ProfileSnapshot(BaseModel):
    """The latest saved snapshot and its displayed ranking."""

    run_id: int
    username: str
    collected_at: datetime
    closest_to_completion: list[RankedGame]
    player_profile: ProfileCandidate | None = None


class ProfileSearchResult(BaseModel):
    """Lightweight player match returned before game progress is collected."""

    candidates: list[ProfileCandidate]
    warning: str | None = None


app = FastAPI(
    title="RetroAchievements Data Engine API",
    description="Search player accounts, collect snapshots, and read saved progress rankings.",
    version="0.1.0",
)


def _exact_profile_search_fallback(username: str) -> ProfileSearchResult:
    """Try the documented exact-name API if the website search is unavailable."""
    api_key = os.getenv("RA_API_KEY")
    if not api_key:
        return ProfileSearchResult(
            candidates=[],
            warning="Player suggestions are unavailable. Configure RA_API_KEY to try an exact username.",
        )

    try:
        profile = RetroAchievementsClient(api_key).get_user_profile(username)
    except RetroAchievementsUserNotFoundError:
        return ProfileSearchResult(
            candidates=[],
            warning="Player suggestions are unavailable. Try searching for the exact username.",
        )
    except RetroAchievementsAPIError:
        return ProfileSearchResult(
            candidates=[],
            warning="Player suggestions are unavailable, and exact-name lookup could not be completed. Try again later.",
        )

    return ProfileSearchResult(
        candidates=[ProfileCandidate(
            username=profile["User"],
            avatar_path=profile.get("UserPic"),
            member_since=profile.get("MemberSince"),
            motto=profile.get("Motto"),
            total_points=profile.get("TotalPoints"),
            total_true_points=profile.get("TotalTruePoints"),
        )],
        warning="Player suggestions are unavailable; showing an exact username match only.",
    )


@app.get("/api/profiles/search", response_model=ProfileSearchResult)
def search_profiles(q: str = Query(min_length=3, max_length=64)) -> ProfileSearchResult:
    """Search public account identities; this endpoint never collects or saves progress."""
    try:
        response = requests.get(
            "https://retroachievements.org/api/search",
            params={"q": q.strip(), "scope": "users"},
            headers={"Accept": "application/json"},
            timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.exceptions.JSONDecodeError:
        return _exact_profile_search_fallback(q.strip())
    except requests.exceptions.HTTPError:
        return _exact_profile_search_fallback(q.strip())
    except requests.exceptions.RequestException:
        return _exact_profile_search_fallback(q.strip())

    results_by_scope = payload.get("results") if isinstance(payload, dict) else None
    results = results_by_scope.get("users") if isinstance(results_by_scope, dict) else None
    if not isinstance(results, list):
        raise HTTPException(
            status_code=502,
            detail="RetroAchievements returned an unexpected search response.",
        )

    candidates = []
    for item in results:
        if not isinstance(item, dict):
            continue
        username = item.get("username") or item.get("displayName")
        if not isinstance(username, str) or not username.strip():
            continue
        candidates.append(ProfileCandidate(
            username=username,
            avatar_path=item.get("avatarUrl"),
            motto=item.get("motto"),
            total_points=item.get("points"),
            total_true_points=None,
        ))

    return ProfileSearchResult(candidates=candidates)


@app.get("/api/profiles/{username}", response_model=ProfileSnapshot)
def read_profile(
    username: str = Path(min_length=1, max_length=64),
) -> ProfileSnapshot:
    """Return the latest saved snapshot for one username."""
    try:
        snapshot = get_latest_profile_view(username)
    except psycopg.Error:
        raise HTTPException(
            status_code=503,
            detail="Saved data could not be loaded. Check the database connection.",
        ) from None

    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail="No saved collection was found for that username.",
        )

    return ProfileSnapshot.model_validate(snapshot)


@app.get("/api/profiles/{username}/lookup", response_model=ProfileCandidate)
def lookup_profile(
    username: str = Path(min_length=1, max_length=64),
) -> ProfileCandidate:
    """Look up one exact RetroAchievements username for confirmation."""
    api_key = os.getenv("RA_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="RA_API_KEY is not configured on the Python backend.",
        )

    try:
        profile = RetroAchievementsClient(api_key).get_user_profile(username)
    except RetroAchievementsUserNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except RetroAchievementsAPIError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None

    return ProfileCandidate(
        username=profile["User"],
        avatar_path=profile.get("UserPic"),
        member_since=profile.get("MemberSince"),
        motto=profile.get("Motto"),
        total_points=profile.get("TotalPoints"),
        total_true_points=profile.get("TotalTruePoints"),
    )


@app.post("/api/profiles/{username}/refresh", response_model=ProfileSnapshot)
def refresh_profile(
    username: str = Path(min_length=1, max_length=64),
) -> ProfileSnapshot:
    """Collect fresh data from RetroAchievements, persist it, and return it."""
    api_key = os.getenv("RA_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="RA_API_KEY is not configured on the Python backend.",
        )

    try:
        collect_user(username, RetroAchievementsClient(api_key))
    except CollectionError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None

    try:
        snapshot = get_latest_profile_view(username)
    except psycopg.Error:
        raise HTTPException(
            status_code=503,
            detail="The new collection was saved, but its results could not be loaded.",
        ) from None

    if snapshot is None:
        raise HTTPException(
            status_code=500,
            detail="The collection completed, but its saved snapshot could not be found.",
        )

    return ProfileSnapshot.model_validate(snapshot)
