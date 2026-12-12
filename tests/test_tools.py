"""Test filter + search WITHOUT any AI.   Run:  python -m tests.test_tools
The date is fixed so results never change."""
from datetime import date
from tools import helpers
from build_db import build
from tools.tools import filter_scholarships, search_text

build()
helpers.TODAY = date(2026, 12, 6)
ids = lambda r: {x["id"] for x in r["results"]}
ALL = 100

# ---------------- FEATURE 1: filter ----------------
# 1. Typical student -> DEAI (19) in, closed Chevening (1) out, nothing closed shown
r = filter_scholarships(level="master", field="computer science", nationality="palestinian",
                        open_only=True, limit=ALL)
assert 19 in ids(r) and 1 not in ids(r)
assert all(x["status"] not in ("closed", "likely_closed") for x in r["results"])

# 2. Wrong field: SPOT (17, social sciences) never shown to CS students
assert 17 not in ids(filter_scholarships(field="computer science", limit=ALL))

# 3. GPA and IELTS limits: AUC needs GPA 3.2 (39); TU Delft needs IELTS 7.0 (41)
assert 39 not in ids(filter_scholarships(gpa=3.0, limit=ALL))
assert 39 in ids(filter_scholarships(gpa=3.5, limit=ALL))
assert 41 not in ids(filter_scholarships(ielts=6.5, limit=ALL))

# 4. Gender: Salam (6) is women-only
assert 6 not in ids(filter_scholarships(gender="male", limit=ALL))
assert 6 in ids(filter_scholarships(gender="female", limit=ALL))

# 5. Nationality: KTH (25, non-eu) open to Palestinians not Germans; Goldsmiths (3) Palestinian-only
assert 25 in ids(filter_scholarships(nationality="palestinian", limit=ALL))
assert 25 not in ids(filter_scholarships(nationality="german", limit=ALL))
assert 3 not in ids(filter_scholarships(nationality="egyptian", limit=ALL))

# 6. Fully funded (tuition AND living): KTH (25) out, DEAI (19) in
r = ids(filter_scholarships(fully_funded=True, limit=ALL))
assert 25 not in r and 19 in r

# 7. No work experience -> Chevening (1) hidden
assert 1 not in ids(filter_scholarships(has_work_experience=False, limit=ALL))

# 8. Status computed from the date
r = filter_scholarships(nationality="palestinian", open_only=True, limit=ALL)
fr = next(x for x in r["results"] if x["id"] == 30)                   # France Excellence
assert fr["status"] == "closing_soon" and fr["days_left"] == 19
assert next(x for x in r["results"] if x["id"] == 28)["status"] == "rolling"   # INSAIT

# 9. Zero results -> note, nothing invented
r = filter_scholarships(level="bachelor", country="japan")
assert r["count"] == 0 and "note" in r

# ---------------- FEATURE 2: search ----------------
# 10. English keywords; prefix match (refugee -> refugees)
r = search_text("work experience")
assert r["results"][0]["id"] == 1 and "[" in r["results"][0]["matched_text"]
assert {39, 9} <= ids(search_text("refugee", limit=10))

# 11. Arabic search through tags_ar
assert 19 in ids(search_text("ذكاء اصطناعي", limit=20))
assert 3 in ids(search_text("فلسطين", limit=20))

# 12. Search inside filter results only
open_cs = [x["id"] for x in filter_scholarships(level="master", field="computer science",
                                                open_only=True, limit=ALL)["results"]]
r = search_text("interview", ids=open_cs)
assert r["count"] >= 1 and ids(r) <= set(open_cs)

# 13. Whole questions with filler words, Arabic prefixes (لل / ال), language column
for q in ["هل في منح للاجئين؟", "اللاجئين", "scholarships for refugees"]:
    assert ids(search_text(q)) == {39, 9}, q
assert 41 in ids(search_text("IELTS", limit=10))                    # from language_req

# 14. Nothing found -> "not stated" note; empty keywords -> error
assert search_text("xylophone")["count"] == 0
assert "error" in search_text("   ")

print("All 14 tool tests passed ✅")
