"""JSON API for the React profile browser."""

import os
import threading
import uuid
from datetime import datetime

import psycopg
import requests
from fastapi import BackgroundTasks, FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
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
    """A game in one of the profile's three ranking modes."""

    game_id: int
    title: str
    num_awarded: int | None = None
    remaining_achievements: int | None = None
    completion_percent: float | None = None
    remaining_points: int | None = None
    point_progress_percent: float | None = None
    balanced_opportunity_score: float | None = None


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
    most_remaining_points: list[RankedGame]
    balanced_opportunities: list[RankedGame]
    player_profile: ProfileCandidate | None = None


class ProfileSearchResult(BaseModel):
    """Lightweight player match returned before game progress is collected."""

    candidates: list[ProfileCandidate]
    warning: str | None = None


class RefreshJob(BaseModel):
    """State for a collection running outside the HTTP request."""

    job_id: str
    username: str
    status: str
    message: str
    run_id: int | None = None


app = FastAPI(
    title="RetroAchievements Data Engine API",
    description="Search player accounts, collect snapshots, and read saved progress rankings.",
    version="0.1.0",
)
allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
_refresh_jobs: dict[str, RefreshJob] = {}
_refresh_jobs_lock = threading.Lock()


def _run_profile_refresh(job_id: str, username: str, api_key: str) -> None:
    """Collect one profile and record the outcome for the polling client."""
    try:
        result = collect_user(
            username,
            RetroAchievementsClient(api_key),
            include_game_details=False,
            include_rankings=False,
        )
    except CollectionError as error:
        with _refresh_jobs_lock:
            _refresh_jobs[job_id] = _refresh_jobs[job_id].model_copy(update={
                "status": "failed",
                "message": str(error),
            })
        return
    except Exception:
        with _refresh_jobs_lock:
            _refresh_jobs[job_id] = _refresh_jobs[job_id].model_copy(update={
                "status": "failed",
                "message": "The refresh failed unexpectedly. Check the backend logs.",
            })
        return

    with _refresh_jobs_lock:
        _refresh_jobs[job_id] = _refresh_jobs[job_id].model_copy(update={
            "status": "complete",
            "message": "The profile snapshot is ready.",
            "run_id": result.run_id,
        })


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


@app.post(
    "/api/profiles/{username}/refresh",
    response_model=RefreshJob,
    status_code=202,
)
def refresh_profile(
    background_tasks: BackgroundTasks,
    username: str = Path(min_length=1, max_length=64),
) -> RefreshJob:
    """Start a fresh collection without holding the browser request open."""
    api_key = os.getenv("RA_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="RA_API_KEY is not configured on the Python backend.",
        )

    with _refresh_jobs_lock:
        existing_job = next(
            (
                job for job in _refresh_jobs.values()
                if job.username.casefold() == username.casefold()
                and job.status == "running"
            ),
            None,
        )
        if existing_job is not None:
            return existing_job

        job = RefreshJob(
            job_id=uuid.uuid4().hex,
            username=username,
            status="running",
            message="Collecting profile and game progress from RetroAchievements.",
        )
        _refresh_jobs[job.job_id] = job
        background_tasks.add_task(_run_profile_refresh, job.job_id, username, api_key)
        return job


@app.get("/api/refresh-jobs/{job_id}", response_model=RefreshJob)
def read_refresh_job(job_id: str) -> RefreshJob:
    """Return the latest state for a background profile collection."""
    with _refresh_jobs_lock:
        job = _refresh_jobs.get(job_id)
    if job is None:
        raise HTTPException(
            status_code=404,
            detail="This refresh job is no longer available. Reload the saved profile.",
        ) from None
    return job
