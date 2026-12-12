"""Tool registry. The agent imports only this file.

To add a tool: create tools/<name>.py with a function and a SCHEMA, then add it below.
"""
from tools.filter_scholarships import SCHEMA as FILTER_SCHEMA, filter_scholarships
from tools.search_text import SCHEMA as SEARCH_SCHEMA, search_text

# what the AI sees (descriptions)
TOOL_SCHEMAS = [FILTER_SCHEMA, SEARCH_SCHEMA]

# what the agent can run
TOOLS = {"filter_scholarships": filter_scholarships, "search_text": search_text}