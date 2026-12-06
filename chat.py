"""Talk to the agent in the terminal.   Run:  python chat.py"""
import json
import sys

from agent import ScholarshipAgent

sys.stdout.reconfigure(encoding="utf-8")     # Arabic prints correctly on Windows

agent = ScholarshipAgent()
print(f"Scholarship Finder ({agent.model}). Type 'exit' to quit.")

while True:
    text = input("\nYou: ").strip()
    if not text:
        continue
    if text.lower() in ("exit", "quit"):
        break
    out = agent.chat(text)
    for s in out["steps"]:
        if "action" in s:
            obs = s["observation"]
            info = obs.get("error") or f"{obs.get('count', 'ok')} results"
            print(f"  [Action] {s['action']}({json.dumps(s['args'], ensure_ascii=False)}) -> {info}")
        else:
            print(f"  [Validator] {'; '.join(s['problems'])}")
    print(f"\nAgent: {out['answer']}")
    if not out["validation"]["ok"]:
        print("  (warning: " + "; ".join(out["validation"]["problems"]) + ")")
