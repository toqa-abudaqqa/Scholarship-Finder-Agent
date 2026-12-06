"""STEP 1: load scholarships.csv into SQLite + build the full-text search index.
Run:  python build_db.py      (again every time you edit the CSV)"""
import csv
import sqlite3

from config import CSV_PATH, DB_PATH

# column -> SQL type, in the same order as the CSV header
COLUMNS = {
    "id": "INTEGER PRIMARY KEY", "name": "TEXT NOT NULL", "provider": "TEXT", "country": "TEXT",
    "level": "TEXT", "fields": "TEXT", "min_gpa": "REAL", "ielts_min": "REAL",
    "language_req": "TEXT", "nationality_req": "TEXT", "gender": "TEXT", "age_max": "INTEGER",
    "needs_work_experience": "TEXT", "needs_offer_first": "TEXT", "in_person": "TEXT",
    "funding_type": "TEXT", "covers_tuition": "TEXT", "covers_living": "TEXT",
    "covers_travel": "TEXT", "deadline": "TEXT", "deadline_type": "TEXT", "tags": "TEXT",
    "tags_ar": "TEXT", "requirements_text": "TEXT", "url": "TEXT NOT NULL",
}
# text columns we filter on: lowercase so "Master" and "master" match
LOWER = {"country", "level", "fields", "nationality_req", "gender", "funding_type", "tags",
         "deadline_type", "needs_work_experience", "needs_offer_first", "in_person",
         "covers_tuition", "covers_living", "covers_travel"}


def convert(col, value):
    value = (value or "").strip()
    if value == "":
        return None                                  # empty = "not stated"
    kind = COLUMNS[col]
    if kind.startswith("INTEGER"):
        return int(float(value))
    if kind == "REAL":
        return float(value)
    return value.lower() if col in LOWER else value


def build():
    # utf-8-sig also accepts files saved by Excel as "CSV UTF-8"
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = set(COLUMNS) - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f"CSV is missing columns: {sorted(missing)}")
        rows = [{c: convert(c, r[c]) for c in COLUMNS} for r in reader]

    if any("???" in (r["tags_ar"] or "") for r in rows):
        raise SystemExit("Arabic text is broken ('???'). In Excel use Save As > 'CSV UTF-8'.")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("DROP TABLE IF EXISTS search_index")
    conn.execute("DROP TABLE IF EXISTS scholarships")
    conn.execute("CREATE TABLE scholarships (" +
                 ", ".join(f"{c} {t}" for c, t in COLUMNS.items()) + ")")
    conn.executemany(f"INSERT INTO scholarships VALUES ({', '.join(':' + c for c in COLUMNS)})", rows)

    # full-text index (FTS5) used by search_text()
    conn.execute("""CREATE VIRTUAL TABLE search_index USING fts5(
                        name, tags, tags_ar, requirements_text, language_req,
                        content='scholarships', content_rowid='id')""")
    conn.execute("INSERT INTO search_index(search_index) VALUES('rebuild')")
    conn.commit()
    count = conn.execute("SELECT COUNT(*) FROM scholarships").fetchone()[0]
    conn.close()
    print(f"Saved {count} scholarships to {DB_PATH.name} (with search index)")


if __name__ == "__main__":
    build()
