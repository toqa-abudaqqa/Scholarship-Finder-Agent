"""Settings in one place. The API key is read from the .env file, never written in code."""
from pathlib import Path
import os

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent          # the project folder, wherever you run from
load_dotenv(HERE / ".env")

CSV_PATH = HERE / "data" / "scholarships.csv"
print(CSV_PATH, CSV_PATH.exists())
DB_PATH = HERE / "scholarships.db"
LOG_DIR = HERE / "logs"

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
MODEL = os.getenv("MODEL", "openai/gpt-4o-mini").strip()
