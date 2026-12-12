"""Test the agent loop and validator with a FAKE LLM (no API key, no cost).
Run:  python -m tests.test_agent"""
import json
import shutil
from datetime import date
from types import SimpleNamespace as NS

import tools.tools as tools
from build_db import build
from agent import ScholarshipAgent
from config import LOG_DIR
from validator import validate

build()
tools.TODAY = date(2026, 12, 6)


def call(name, args, n=0):
    return NS(id=f"call_{n}", function=NS(name=name, arguments=json.dumps(args)))


def reply(content=None, calls=None):
    return NS(choices=[NS(message=NS(content=content, tool_calls=calls))])


class FakeLLM:
    def __init__(self, script):
        self.script, self.sent = list(script), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        self.sent.append(kw["messages"])
        return self.script.pop(0)


DEAI_URL = "https://deai.ulb.be/home/students/admission"

# --- validator ---
assert validate(f"DEAI (#19) {DEAI_URL}", {19})["ok"]
assert not validate("Fake Scholarship (#99)", {99})["ok"]           # not in database
assert not validate("DEAI (#19)", set())["ok"]                      # never looked up
assert not validate("https://fake.example.com", set())["ok"]        # unknown link
assert not validate("Chevening (#1) is great", {1})["ok"]           # closed, not said
assert validate("Chevening (#1) is closed this year", {1})["ok"]

# --- 1. profile -> filter -> search -> answer ---
llm = FakeLLM([
    reply("Save profile, then filter.", [
        call("update_profile", {"level": "master", "field": "computer science"}, 1),
        call("filter_scholarships", {"level": "master", "field": "computer science", "open_only": True}, 2)]),
    reply("Now check which need an interview.", [call("search_text", {"keywords": "interview", "ids": [6, 19, 22]}, 3)]),
    reply(f"DEAI (#19) closes 11 Jan 2027. {DEAI_URL}"),
])
agent = ScholarshipAgent(client=llm, model="fake")
out = agent.chat("CS master's, which need an interview?")
assert [s["action"] for s in out["steps"]] == ["update_profile", "filter_scholarships", "search_text"]
assert out["validation"]["ok"] and agent.memory.profile["field"] == "computer science"
assert agent.memory.shown_ids == [19]

# memory goes to the model on the next turn
llm.script.append(reply("Which country?"))
agent.chat("thanks")
assert "computer science" in llm.sent[-1][0]["content"]

# --- 2. invented scholarship caught, model fixes it ---
llm = FakeLLM([
    reply(None, [call("filter_scholarships", {"field": "computer science"})]),
    reply("Try the Super AI Scholarship (#77)!"),
    reply(f"DEAI (#19). {DEAI_URL}"),
])
out = ScholarshipAgent(client=llm, model="fake").chat("CS?")
assert out["validation"]["ok"] and "#77" not in out["answer"]

# --- 3. keeps inventing -> safe message ---
llm = FakeLLM([reply("Super (#77)"), reply("Still (#77)")])
out = ScholarshipAgent(client=llm, model="fake").chat("anything")
assert "#77" not in out["answer"] and "couldn't verify" in out["answer"]

# --- 4. bad tool arguments -> error to the model, no crash ---
llm = FakeLLM([reply(None, [call("filter_scholarships", {"level": "master", "colour": "blue"})]), reply("Sorry.")])
out = ScholarshipAgent(client=llm, model="fake").chat("x")
assert "error" in out["steps"][0]["observation"]

# --- 5. AI service down -> friendly message ---
def boom(**kw):
    raise ConnectionError("no internet")
out = ScholarshipAgent(client=NS(chat=NS(completions=NS(create=boom))), model="fake").chat("hi")
assert "not reachable" in out["answer"]

# --- 6. C3: filter with no level/field -> blocked, agent must ask ---
llm = FakeLLM([reply(None, [call("filter_scholarships", {"open_only": True})]),
               reply("Which level and field are you interested in?")])
out = ScholarshipAgent(client=llm, model="fake").chat("I want a scholarship")
obs = out["steps"][0]["observation"]
assert obs["need_more_info"] and obs["count"] == 0

# --- 7. memory fills missing criteria: level/field told earlier, filter called without them ---
llm = FakeLLM([reply(None, [call("update_profile", {"level": "master", "field": "computer science"})]),
               reply("Saved. Anything else?"),
               reply(None, [call("filter_scholarships", {"open_only": True}, 1)]),
               reply(f"DEAI (#19). {DEAI_URL}")])
agent = ScholarshipAgent(client=llm, model="fake")
agent.chat("master in computer science")
out = agent.chat("show me open ones")
assert out["steps"][0]["args"]["level"] == "master" and out["steps"][0]["observation"]["count"] > 0

shutil.rmtree(LOG_DIR, ignore_errors=True)
print("All agent tests passed ✅")
