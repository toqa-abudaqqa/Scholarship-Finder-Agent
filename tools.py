"""The agent's tools. This version has exactly TWO features:

    FEATURE 1  filter_scholarships(...)         structured SQL filtering
    FEATURE 2  search_text(keywords, ids=None)  keyword search over tags and requirements text

Everything else in this file is a private helper (name starts with "_"):
it is used inside the two features and is NOT a tool the AI can call.
"""
import re
import sqlite3
from datetime import date

from config import DB_PATH

TODAY = None   # tests set a fixed date here; None = the real current date


# =====================================================================
# Private helpers
# =====================================================================
def _today():
    return TODAY or date.today()


def _connect():
    """Open the database, with a clear message if build_db.py was not run."""
    if not DB_PATH.exists():
        raise FileNotFoundError("scholarships.db not found. Run: python build_db.py")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='scholarships'").fetchone():
        conn.close()
        raise FileNotFoundError("scholarships.db is empty. Run: python build_db.py")
    return conn


def _status_today(deadline, deadline_type):
    """Part of every result: (status, days_left) computed from today's date.
    open / closing_soon (< 30 days) / expected / likely_closed / rolling / closed / unknown"""
    if deadline_type == "rolling":
        return "rolling", None
    if deadline_type == "closed":
        return "closed", None
    if not deadline:
        return "unknown", None
    days = (date.fromisoformat(deadline) - _today()).days
    if days < 0:
        return ("likely_closed" if deadline_type == "expected" else "closed"), days
    if deadline_type == "expected":
        return "expected", days
    return ("closing_soon" if days < 30 else "open"), days


def _with_status(row):
    row = dict(row)
    row["status"], row["days_left"] = _status_today(row["deadline"], row["deadline_type"])
    return row


# columns returned in every result (short, so the AI's context stays small)
RESULT_COLUMNS = ["id", "name", "country", "level", "funding_type",
                  "deadline", "deadline_type", "url"]


# =====================================================================
# FEATURE 1: filter_scholarships
# =====================================================================
EU_UK = {"british", "german", "french", "italian", "spanish", "dutch", "swedish", "finnish",
         "belgian", "austrian", "irish", "portuguese", "greek", "polish"}


def filter_scholarships(level=None, field=None, gpa=None, ielts=None, age=None, gender=None,
                        nationality=None, country=None, fully_funded=False,
                        has_work_experience=None, open_only=False, limit=10):
    """Scholarships matching ALL given criteria. None = criterion not used.
    An empty value in the data means 'not stated', so it never excludes the student."""
    where, params = [], []

    if level:
        where.append("level LIKE ?")
        params.append(f"%{level.lower().strip()}%")
    if field:                                       # 'all' = accepts any field
        where.append("(fields = 'all' OR fields LIKE ?)")
        params.append(f"%{field.lower().strip()}%")
    if gpa is not None:
        where.append("(min_gpa IS NULL OR min_gpa <= ?)")
        params.append(float(gpa))
    if ielts is not None:
        where.append("(ielts_min IS NULL OR ielts_min <= ?)")
        params.append(float(ielts))
    if age is not None:
        where.append("(age_max IS NULL OR age_max >= ?)")
        params.append(int(age))
    if gender and gender.lower().strip() in ("male", "man", "m"):
        where.append("gender = 'any'")              # women-only awards hidden for men
    if nationality:                                 # 'any' = everyone, 'non-eu' = outside EU/UK
        nat = nationality.lower().strip()
        open_to = ["any"] if nat in EU_UK else ["any", "non-eu", "non-uk"]
        where.append(f"(nationality_req IN ({','.join('?' * len(open_to))}) "
                     "OR nationality_req LIKE ?)")
        params += open_to + [f"%{nat}%"]
    if country:
        where.append("country LIKE ?")
        params.append(f"%{country.lower().strip()}%")
    if fully_funded:                                # tuition AND living covered
        where.append("covers_tuition = 'yes' AND covers_living = 'yes'")
    if has_work_experience is False:
        where.append("(needs_work_experience IS NULL OR needs_work_experience != 'yes')")
    if open_only:                                   # hide rounds that are over
        where.append("NOT (deadline_type = 'closed' OR (deadline IS NOT NULL AND deadline < ?))")
        params.append(_today().isoformat())

    sql = f"SELECT {', '.join(RESULT_COLUMNS)} FROM scholarships"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY deadline IS NULL, deadline LIMIT ?"   # closest deadline first
    params.append(int(limit))

    with _connect() as conn:
        rows = [_with_status(r) for r in conn.execute(sql, params)]

    result = {"count": len(rows), "results": rows}
    if not rows:
        result["note"] = ("No scholarships match all filters. Suggest relaxing ONE condition "
                          "(e.g. country, fully_funded, open_only). Do not invent results.")
    return result


# =====================================================================
# FEATURE 2: search_text
# =====================================================================
# filler words in questions that carry no meaning for the search
STOP_WORDS = {
    "scholarship", "scholarships", "for", "the", "a", "an", "any", "is", "are", "there",
    "which", "what", "do", "does", "need", "needs", "with", "of", "to", "in", "me", "i",
    "هل", "في", "فيه", "منح", "منحة", "منحه", "المنح", "عن", "يوجد", "اي", "أي", "التي",
    "الي", "إلى", "على", "من", "ما", "هي", "لي", "بدي", "اريد", "أريد",
}
# Arabic prefixes: و/ف (and), ب (with), ك (like), ل (for), ال (the) and combinations
AR_PREFIXES = ("وبال", "وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ل", "ف")


def _word_forms(word):
    """A word and its forms without Arabic prefixes: للاجئين -> لاجئين."""
    forms = {word}
    for p in AR_PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= 3:
            rest = word[len(p):]
            forms.add(rest)
            if p == "لل":                           # ل + ال + لاجئين is written للاجئين
                forms.add("ل" + rest)
    return forms


def _match_query(keywords, joiner):
    """'هل في منح للاجئين' -> ("لاجئين"* OR "للاجئين"* ...)   ("refugee"* finds refugees)"""
    words = re.findall(r"\w+", (keywords or "").lower())
    words = [w for w in words if w not in STOP_WORDS] or words
    groups = ["(" + " OR ".join(f'"{f}"*' for f in sorted(_word_forms(w))) + ")" for w in words]
    return f" {joiner} ".join(groups)


def search_text(keywords, ids=None, limit=5):
    """Keyword search (English or Arabic) in name, tags, requirements and language text.
    Returns the matching sentence. ids = search only inside these scholarships."""
    if not re.findall(r"\w+", keywords or ""):
        return {"error": "Give at least one keyword."}

    def run(joiner):
        sql = (f"SELECT {', '.join('s.' + c for c in RESULT_COLUMNS)}, "
               "snippet(search_index, -1, '[', ']', '...', 15) AS matched_text "
               "FROM search_index JOIN scholarships s ON s.id = search_index.rowid "
               "WHERE search_index MATCH ?")
        params = [_match_query(keywords, joiner)]
        if ids:
            sql += f" AND s.id IN ({','.join('?' * len(ids))})"
            params += [int(i) for i in ids]
        sql += " ORDER BY bm25(search_index) LIMIT ?"           # best match first
        params.append(int(limit))
        with _connect() as conn:
            return [_with_status(r) for r in conn.execute(sql, params)]

    rows, mode = run("AND"), "all words"         # first: every keyword must appear
    if not rows:
        rows, mode = run("OR"), "any word"       # second try: any keyword
    if not rows:
        return {"count": 0, "results": [],
                "note": "Not found in the requirements text. Say it is not stated; do not guess."}
    return {"count": len(rows), "match_mode": mode, "results": rows}


# =====================================================================
# Tool registration: what the AI sees (descriptions) and can run (TOOLS)
# =====================================================================
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "filter_scholarships",
        "description": ("Find scholarships matching the student's clear criteria. Use FIRST when the "
                        "profile has values. Returns ids, deadline status and links."),
        "parameters": {"type": "object", "properties": {
            "level": {"type": "string", "enum": ["bachelor", "master", "phd"]},
            "field": {"type": "string", "description": "Full name: computer science, engineering, "
                      "artificial intelligence, data science, mathematics (not 'CS')"},
            "gpa": {"type": "number", "description": "GPA on a 4.0 scale"},
            "ielts": {"type": "number", "description": "IELTS overall band"},
            "age": {"type": "integer"},
            "gender": {"type": "string", "enum": ["male", "female"]},
            "nationality": {"type": "string", "description": "e.g. palestinian, egyptian"},
            "country": {"type": "string", "description": "Country of study, e.g. germany"},
            "fully_funded": {"type": "boolean", "description": "Only awards covering tuition AND living"},
            "has_work_experience": {"type": "boolean", "description": "false hides awards needing work experience"},
            "open_only": {"type": "boolean", "description": "Hide closed scholarships"},
        }},
    }},
    {"type": "function", "function": {
        "name": "search_text",
        "description": ("Keyword search (English or Arabic) in requirements, tags and names, for things "
                        "that are not filters: interview, refugees, research proposal, IELTS, letters. "
                        "Pass only the key words. Pass ids from filter_scholarships to search inside them."),
        "parameters": {"type": "object", "properties": {
            "keywords": {"type": "string"},
            "ids": {"type": "array", "items": {"type": "integer"}},
        }, "required": ["keywords"]},
    }},
]

TOOLS = {"filter_scholarships": filter_scholarships, "search_text": search_text}
