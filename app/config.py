"""Application configuration loaded from environment variables with sensible defaults."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Resolve the project root folder (parent of the `app/` directory)
BASE_DIR = Path(__file__).resolve().parent.parent

# Load variables from `.env` if present (does nothing if `.env` does not exist)
load_dotenv(BASE_DIR / ".env")

APP_NAME: str = os.getenv("APP_NAME", "Webhook Validation Pipeline")
API_HOST: str = os.getenv("API_HOST", "127.0.0.1")
API_PORT: int = int(os.getenv("API_PORT", "8000"))

# Default SQLite database path inside `<project_root>/data/webhooks.db`
_default_db = BASE_DIR / "data" / "webhooks.db"
_raw_db_path = os.getenv("DATABASE_PATH", str(_default_db))

# If a relative path is provided in `.env`, resolve it relative to the project root
DATABASE_PATH: Path = (
    Path(_raw_db_path)
    if Path(_raw_db_path).is_absolute()
    else BASE_DIR / _raw_db_path
)
