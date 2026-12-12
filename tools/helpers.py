"""Shared helpers used by every tool: database connection, today's date, deadline status.
These are NOT tools. The AI cannot call them."""
import sqlite3
from datetime import date

from config import DB_PATH

TODAY = None   # tests set a fixed date here (tools.helpers.TODAY = date(...)); None = real date

# columns returned in every result (short, so the AI's context stays small)
RESULT_COLUMNS = ["id", "name", "country", "level", "funding_type",
                  "deadline", "deadline_type", "url"]


def today():
    return TODAY or date.today()


def connect():
    """Open the database, with a clear message if build_db.py was not run."""
    if not DB_PATH.exists():
        raise FileNotFoundError("scholarships.db not found. Run: python build_db.py")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='scholarships'").fetchone():
        conn.close()
        raise FileNotFoundError("scholarships.db is empty. Run: python build_db.py")
    return conn


def status_today(deadline, deadline_type):
    """Part of every result: (status, days_left) computed from today's date.
    open / closing_soon (< 30 days) / expected / likely_closed / rolling / closed / unknown"""
    if deadline_type == "rolling":
        return "rolling", None
    if deadline_type == "closed":
        return "closed", None
    if not deadline:
        return "unknown", None
    days = (date.fromisoformat(deadline) - today()).days
    if days < 0:
        return ("likely_closed" if deadline_type == "expected" else "closed"), days
    if deadline_type == "expected":
        return "expected", days
    return ("closing_soon" if days < 30 else "open"), days


def with_status(row):
    row = dict(row)
    row["status"], row["days_left"] = status_today(row["deadline"], row["deadline_type"])
    return row