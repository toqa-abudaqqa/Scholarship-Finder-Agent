"""TOOL 2: search_text. Keyword search (English or Arabic) over tags and requirements text."""
import re

from tools.helpers import RESULT_COLUMNS, connect, with_status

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
        with connect() as conn:
            return [with_status(r) for r in conn.execute(sql, params)]

    rows, mode = run("AND"), "all words"         # first: every keyword must appear
    if not rows:
        rows, mode = run("OR"), "any word"       # second try: any keyword
    if not rows:
        return {"count": 0, "results": [],
                "note": "Not found in the requirements text. Say it is not stated; do not guess."}
    return {"count": len(rows), "match_mode": mode, "results": rows}


# What the AI sees: the description is how it decides when to use this tool.
SCHEMA = {"type": "function", "function": {
    "name": "search_text",
    "description": ("Keyword search (English or Arabic) in requirements, tags and names, for things "
                    "that are not filters: interview, refugees, research proposal, IELTS, letters. "
                    "Pass only the key words. Pass ids from filter_scholarships to search inside them."),
    "parameters": {"type": "object", "properties": {
        "keywords": {"type": "string"},
        "ids": {"type": "array", "items": {"type": "integer"}},
    }, "required": ["keywords"]},
}}