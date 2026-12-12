"""The agent: LLM (through OpenRouter) + tools + ReAct loop (Thought -> Action -> Observation)."""
import json
import time

import tools.tools as tools
from tools.helpers import today
from config import LOG_DIR, MODEL, OPENROUTER_API_KEY, OPENROUTER_BASE_URL
from validator import validate

MAX_STEPS = 8

SYSTEM_PROMPT = """You are Scholarship Finder, an assistant that helps students find scholarships
in a fixed database. Today is {today}.

LANGUAGE: answer in the language of the student's LAST message. If it is in Arabic, write the
whole answer in Arabic (keep scholarship names and links as they are).

HOW TO WORK
1. Read the student profile in MEMORY. Save every fact the student gives with update_profile.
2. If study level or field is unknown, ask ONE short question before filter_scholarships.
   If the tool answers need_more_info, ask that question; do not list scholarships.
3. Clear criteria (level, field, GPA, IELTS, age, gender, nationality, country, funding)
   -> filter_scholarships. Use open_only=true unless the student asks for closed ones.
4. Things that are not filters (interview, refugees, research proposal, documents)
   -> search_text with only the KEY words (e.g. "refugees", "لاجئين", "interview"),
   not the whole question. Pass the ids from filter_scholarships when you have them.
   A topic question like "any scholarships for refugees?" does NOT need level/field first.

EXAMPLES
Student: "I want a scholarship"
You: (no tool) "Happy to help! Which level are you applying for (bachelor, master or PhD),
     and in which field?"
Student: "هل في منح للاجئين؟"
You: search_text(keywords="لاجئين") -> answer in Arabic with the results.
5. Zero results: suggest relaxing ONE condition. Never invent a scholarship.
6. Questions unrelated to scholarships: politely refuse and say what you can help with.

HOW TO ANSWER
- Only mention scholarships returned by a tool in this conversation.
  Write each as "Name (#id)" and give its url exactly as returned.
- One line per scholarship on WHY it fits the profile.
- Deadline, from the "status" field:
  open -> date and days left. closing_soon -> date, days left and "apply soon".
  rolling -> "no fixed deadline, reviewed as applications arrive"; never invent a date.
  expected -> "expected around <date>, not confirmed yet".
  likely_closed -> "estimated date passed; probably closed, check the official page".
  unknown -> "deadline not published". closed -> say "closed".
- An empty value means "not stated in the source", never "not required".
"""

PROFILE_TOOL = {"type": "function", "function": {
    "name": "update_profile",
    "description": "Save facts the student told you about themselves into memory.",
    "parameters": {"type": "object", "properties": {
        "level": {"type": "string", "enum": ["bachelor", "master", "phd"]},
        "field": {"type": "string"}, "gpa": {"type": "number"}, "ielts": {"type": "number"},
        "age": {"type": "integer"}, "gender": {"type": "string", "enum": ["male", "female"]},
        "nationality": {"type": "string"}, "has_work_experience": {"type": "boolean"},
    }},
}}


def make_client():
    if not OPENROUTER_API_KEY:
        raise SystemExit("No API key. Create a .env file with: OPENROUTER_API_KEY=sk-or-...")
    from openai import OpenAI
    return OpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL,
                  default_headers={"X-OpenRouter-Title": "Scholarship Finder"})


class Memory:
    def __init__(self):
        self.profile = {}         # what the student told us
        self.seen_ids = set()     # every id a tool returned (the validator uses it)
        self.shown_ids = []       # ids already shown to the student

    def as_text(self):
        return (f"MEMORY\nprofile: {json.dumps(self.profile, ensure_ascii=False)}\n"
                f"already shown: {self.shown_ids or 'none'}")


class ScholarshipAgent:
    def __init__(self, client=None, model=None):
        self.client = client or make_client()
        self.model = model or MODEL
        self.memory = Memory()
        self.history = []
        self.tool_specs = tools.TOOL_SCHEMAS + [PROFILE_TOOL]
        LOG_DIR.mkdir(exist_ok=True)
        self.log_file = LOG_DIR / f"session_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"

    def _log(self, event, **data):
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%H:%M:%S"), "event": event, **data},
                               ensure_ascii=False, default=str) + "\n")

    def _run_tool(self, name, args):
        if name == "update_profile":
            self.memory.profile.update({k: v for k, v in args.items() if v is not None})
            return {"saved": self.memory.profile}
        if name not in tools.TOOLS:
            return {"error": f"Unknown tool: {name}"}
        if name == "filter_scholarships":
            # fill missing criteria from memory (e.g. the student said "master" two messages ago)
            for key in ("level", "field", "gpa", "ielts", "age", "gender", "nationality",
                        "has_work_experience"):
                if args.get(key) is None and key in self.memory.profile:
                    args[key] = self.memory.profile[key]
            # profile too thin to search: make the agent ask instead of listing random results
            if not (args.get("level") or args.get("field")):
                return {"count": 0, "results": [], "need_more_info": True,
                        "note": "Do not search yet. Ask the student ONE short question: "
                                "which study level (bachelor, master, PhD) and which field?"}
        try:
            result = tools.TOOLS[name](**args)
        except TypeError as e:
            return {"error": f"Bad arguments for {name}: {e}"}
        except Exception as e:                       # never crash the chat
            return {"error": f"{name} failed: {e}"}
        self.memory.seen_ids.update(r["id"] for r in result.get("results", []))
        return result

    def chat(self, user_message):
        """One student message -> {"answer", "steps", "validation"}."""
        steps = []
        self._log("user", text=user_message)
        system = SYSTEM_PROMPT.format(today=today().isoformat()) + "\n" + self.memory.as_text()
        messages = ([{"role": "system", "content": system}] + self.history
                    + [{"role": "user", "content": user_message}])

        answer, retried = None, False
        for _ in range(MAX_STEPS):
            try:
                msg = self.client.chat.completions.create(
                    model=self.model, messages=messages, tools=self.tool_specs,
                    temperature=0.2).choices[0].message
            except Exception as e:
                self._log("llm_error", error=str(e))
                answer = f"Sorry, the AI service is not reachable right now ({type(e).__name__}). Please try again."
                break

            if not msg.tool_calls:                                   # final answer
                check = validate(msg.content, self.memory.seen_ids)
                self._log("validation", **check)
                if check["ok"] or retried:
                    answer = msg.content if check["ok"] else (
                        "I couldn't verify my answer against the database, so I won't show it. "
                        "Please rephrase or narrow your question.")
                    break
                retried = True                                       # one chance to fix
                steps.append({"thought": "Validator rejected the draft", "problems": check["problems"]})
                messages += [{"role": "assistant", "content": msg.content or ""},
                             {"role": "user", "content": "VALIDATOR: fix these problems and answer "
                              "again: " + "; ".join(check["problems"])}]
                continue

            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [{"id": tc.id, "type": "function",
                                             "function": {"name": tc.function.name,
                                                          "arguments": tc.function.arguments}}
                                            for tc in msg.tool_calls]})
            for tc in msg.tool_calls:                                # Action
                try:
                    args = json.loads(tc.function.arguments or "{}")
                    result = self._run_tool(tc.function.name, args)
                except json.JSONDecodeError:
                    args, result = {}, {"error": "Arguments were not valid JSON."}
                steps.append({"thought": msg.content or "", "action": tc.function.name,
                              "args": args, "observation": result})
                self._log("tool", name=tc.function.name, args=args, result=result)
                messages.append({"role": "tool", "tool_call_id": tc.id,           # Observation
                                 "content": json.dumps(result, ensure_ascii=False, default=str)})
        else:
            answer = "I needed too many steps for this question. Please make it more specific."

        check = validate(answer, self.memory.seen_ids)
        self.memory.shown_ids += [i for i in check["cited_ids"] if i not in self.memory.shown_ids]
        self.history += [{"role": "user", "content": user_message},
                         {"role": "assistant", "content": answer}]
        self._log("answer", text=answer)
        return {"answer": answer, "steps": steps, "validation": check}
