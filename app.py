"""Web interface.   Run:  streamlit run app.py"""
import json

import streamlit as st

from config import DB_PATH, OPENROUTER_API_KEY
from agent import ScholarshipAgent

st.set_page_config(page_title="Scholarship Finder", page_icon="🎓", layout="wide")
st.title("🎓 Scholarship Finder")
st.caption("Searches a sample database of 42 scholarships. Always confirm on the official page.")

if not DB_PATH.exists():
    st.error("Database not found. Run `python build_db.py` first."); st.stop()
if not OPENROUTER_API_KEY:
    st.error("No API key. Add OPENROUTER_API_KEY to the .env file."); st.stop()

if "agent" not in st.session_state:
    st.session_state.agent = ScholarshipAgent()
    st.session_state.chat = []
agent = st.session_state.agent

with st.sidebar:
    st.header("🧠 Memory")
    st.json(agent.memory.profile or {"profile": "empty"})
    st.write("Already shown:", agent.memory.shown_ids or "none")
    st.caption(f"Model: {agent.model}")
    if st.button("New conversation"):
        del st.session_state.agent
        st.rerun()

for role, text, steps, check in st.session_state.chat:
    with st.chat_message(role):
        st.markdown(text)
        if steps:
            with st.expander(f"🔍 Agent steps ({len(steps)})"):
                for i, s in enumerate(steps, 1):
                    if s.get("thought"):
                        st.markdown(f"**Thought {i}:** {s['thought']}")
                    if s.get("action"):
                        st.markdown(f"**Action {i}:** `{s['action']}({json.dumps(s['args'], ensure_ascii=False)})`")
                        st.json(s["observation"], expanded=False)
                    if s.get("problems"):
                        st.warning("Validator: " + "; ".join(s["problems"]))
        if check:
            st.caption("✅ Verified against the database" if check["ok"]
                       else "⚠️ " + "; ".join(check["problems"]))

prompt = st.chat_input("e.g. أنا فلسطينية، خريجة علوم حاسوب، معدلي 3.4، أريد ماجستير ممول بالكامل")
if prompt:
    st.session_state.chat.append(("user", prompt, None, None))
    with st.spinner("Searching..."):
        out = agent.chat(prompt)
    st.session_state.chat.append(("assistant", out["answer"], out["steps"], out["validation"]))
    st.rerun()
