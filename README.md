# Scholarship Finder Agent

AI Agents final project, MIT Program for Gazan Students at AUC, Fall 2026.

A single tool-using agent (ReAct loop) that understands the student, filters a 42-row
scholarship database, searches requirement text in English or Arabic, and answers only
with scholarships it actually found. Uses any tool-calling model through OpenRouter.

## Features

| Feature | Tool | Example question |
|---|---|---|
| Filter | `filter_scholarships` | "Palestinian, CS master's, GPA 3.4, IELTS 6.5, fully funded" |
| Search | `search_text` | "Which of those need an interview?" / "منح للاجئين" |

## Files

| File | Role |
|---|---|
| `scholarships.csv` | Dataset (42 rows, 25 columns, UTF-8) |
| `config.py` | Paths and settings; reads the API key from `.env` |
| `build_db.py` | CSV -> SQLite + full-text search index |
| `tools.py` | The two tools and their descriptions for the LLM |
| `agent.py` | System prompt, memory, ReAct loop, logging |
| `validator.py` | Checks every answer against the database |
| `chat.py` | Terminal chat |
| `app.py` | Streamlit web chat (shows memory and each step) |
| `test_tools.py`, `test_agent.py` | Tests (no API key needed) |

## Setup (Windows, VS Code terminal)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # then open .env and paste your OpenRouter key
python build_db.py
python test_tools.py
python test_agent.py
python chat.py                # or: streamlit run app.py
```

Logs of every conversation are saved in `logs/` (use them as test evidence).

## Data caveat
Sample data collected 2026-12-05 from official pages and scholarship-finder.fly.dev.
Deadlines change every year: always check the official link.
