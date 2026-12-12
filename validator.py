"""Checks the agent's answer against the database BEFORE the student sees it.
  1. every (#id) exists and was returned by a tool in this conversation
  2. every link is a url stored in the database
  3. a closed scholarship is not presented without saying "closed"
"""
import re
import sqlite3

import tools.tools as tools
from config import DB_PATH

ID_RE = re.compile(r"\(#(\d+)\)")
URL_RE = re.compile(r"https?://[^\s)\]>\"'<]+")


def validate(answer, seen_ids):
    problems, cited = [], [int(i) for i in ID_RE.findall(answer or "")]
    conn = sqlite3.connect(DB_PATH)
    rows = {r[0]: r for r in conn.execute("SELECT id, url, deadline, deadline_type FROM scholarships")}
    conn.close()
    urls = {r[1].rstrip("/.") for r in rows.values()}

    for i in cited:
        if i not in rows:
            problems.append(f"#{i} does not exist in the database.")
        elif i not in seen_ids:
            problems.append(f"#{i} was not returned by a tool in this conversation.")
        elif tools._status_today(rows[i][2], rows[i][3])[0] == "closed":
            pos = answer.find(f"(#{i})")
            near = answer[max(0, pos - 300): pos + 300].lower()
            if "closed" not in near and "مغلق" not in near:
                problems.append(f"#{i} is closed but the answer does not say so.")

    for url in URL_RE.findall(answer or ""):
        if url.rstrip("/.") not in urls:
            problems.append(f"Link not in the database: {url}")

    return {"ok": not problems, "problems": problems, "cited_ids": cited}
