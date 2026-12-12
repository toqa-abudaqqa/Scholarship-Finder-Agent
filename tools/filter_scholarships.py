"""TOOL 1: filter_scholarships. Structured SQL filtering."""
from tools.helpers import RESULT_COLUMNS, connect, today, with_status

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
        params.append(today().isoformat())

    sql = f"SELECT {', '.join(RESULT_COLUMNS)} FROM scholarships"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY deadline IS NULL, deadline LIMIT ?"   # closest deadline first
    params.append(int(limit))

    with connect() as conn:
        rows = [with_status(r) for r in conn.execute(sql, params)]

    result = {"count": len(rows), "results": rows}
    if not rows:
        result["note"] = ("No scholarships match all filters. Suggest relaxing ONE condition "
                          "(e.g. country, fully_funded, open_only). Do not invent results.")
    return result


# What the AI sees: the description is how it decides when to use this tool.
SCHEMA = {"type": "function", "function": {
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
}}