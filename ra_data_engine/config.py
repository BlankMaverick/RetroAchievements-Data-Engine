"""Load local development configuration from the project-root .env file."""

from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_environment() -> None:
    """Load .env values without overriding variables already set by the OS."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)
