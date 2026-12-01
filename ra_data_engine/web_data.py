"""Database queries used by the local web application."""

import os

import psycopg
from psycopg.rows import dict_row

from ra_data_engine.database import (
    ANALYSIS_QUERIES,
    DATABASE_CONNECT_TIMEOUT,
    DEFAULT_DATABASE_URL,
)


def get_latest_profile_view(username: str) -> dict | None:
    """Return a user's latest saved snapshot and its three game rankings."""
    database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)

    with psycopg.connect(
        database_url,
        row_factory=dict_row,
        connect_timeout=DATABASE_CONNECT_TIMEOUT,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT run_id, username, collected_at, profile
                   FROM collection_runs
                   WHERE LOWER(username) = LOWER(%s)
                   ORDER BY collected_at DESC, run_id DESC
                   LIMIT 1""",
                (username,),
            )
            snapshot = cursor.fetchone()
            if snapshot is None:
                return None

            stored_profile = snapshot.pop("profile", {})
            if isinstance(stored_profile, dict):
                snapshot["player_profile"] = {
                    "username": stored_profile.get("User") or snapshot["username"],
                    "avatar_path": stored_profile.get("UserPic"),
                    "member_since": stored_profile.get("MemberSince"),
                    "motto": stored_profile.get("Motto"),
                    "total_points": stored_profile.get("TotalPoints"),
                    "total_true_points": stored_profile.get("TotalTruePoints"),
                }

            for ranking in (
                "closest_to_completion",
                "most_remaining_points",
                "balanced_opportunities",
            ):
                cursor.execute(ANALYSIS_QUERIES[ranking], (snapshot["run_id"],))
                snapshot[ranking] = cursor.fetchall()

    return snapshot
