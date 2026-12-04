"""Run the RetroAchievements profile data collection."""

import os

from ra_data_engine.api import RetroAchievementsClient
from ra_data_engine.collection import CollectionError, collect_user
from ra_data_engine.config import load_environment
from ra_data_engine.storage import save_json


def main() -> None:
    """Fetch a player's profile and played-game progress."""
    load_environment()
    api_key = os.getenv("RA_API_KEY")
    if not api_key:
        raise SystemExit("RA_API_KEY environment variable is not set.")

    username = "BlankMaverick"  # Replace with the desired username
    client = RetroAchievementsClient(api_key)

    try:
        result = collect_user(username, client)
    except CollectionError as error:
        raise SystemExit(str(error)) from None

    save_json(result.profile, "user_profile.json")
    save_json(result.progress, "user_completion_progress.json")
    print(
        f"Saved profile and game progress for {username} "
        f"(collection run {result.run_id})."
    )

    rankings = result.rankings

    recommendations = rankings["closest_to_completion"]
    if recommendations:
        print("Closest games to completion:")
        for game in recommendations:
            percentage = game["completion_percent"]
            remaining = game["remaining_achievements"]
            print(f"- {game['title']}: {percentage:.1f}% ({remaining} remaining)")
    else:
        print("No unfinished games with valid achievement counts were found.")

    point_recommendations = rankings["most_remaining_points"]
    if point_recommendations:
        print("Games with the most achievement points remaining:")
        for game in point_recommendations:
            print(f"- {game['title']}: {game['remaining_points']} points remaining")
    else:
        print("No unfinished games with valid point totals were found.")

    balanced_recommendations = rankings["balanced_opportunities"]
    if balanced_recommendations:
        print("Balanced opportunities (remaining points × progress):")
        for game in balanced_recommendations:
            score = game["balanced_opportunity_score"]
            rate = game["point_progress_percent"]
            remaining = game["remaining_points"]
            print(
                f"- {game['title']}: score {score:.1f} "
                f"({remaining} points remaining, {rate:.1f}% earned)"
            )
    else:
        print("No partially progressed games with valid point totals were found.")

    approachable_recommendations = rankings[
        "most_approachable_remaining_achievements"
    ]
    if approachable_recommendations:
        print("Most approachable remaining achievements (community average):")
        for game in approachable_recommendations:
            percentage = game["average_community_unlock_percent"]
            remaining = game["remaining_achievement_count"]
            print(
                f"- {game['title']}: {percentage:.1f}% average community unlock "
                f"rate across {remaining} remaining achievements"
            )
    else:
        print("No community unlock rates were available for balanced opportunities.")


if __name__ == "__main__":
    main()
