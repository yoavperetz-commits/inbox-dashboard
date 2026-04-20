import json
import os
import urllib.parse
import urllib.request
import streamlit as st
from bq_client import run_query
from gemini_client import generate_sql
from chart_builder import auto_chart
from ui_components import get_tokens  # kept for compatibility

MAX_RETRIES = 2

OWNER_EMAIL = "yoav.peretz@fiverr.com"
try:
    SLACK_WEBHOOK_URL = st.secrets.get("slack_questions_webhook", "")
except Exception:
    SLACK_WEBHOOK_URL = ""

URGENCY_LEVELS = ["🟢 Low", "🟡 Medium", "🔴 High", "🚨 Critical"]

SUGGESTIONS = [
    ("📊", "Daily response rate trend for the last 30 days"),
    ("💬", "Average messages per conversation per day (last 2 weeks)"),
    ("📱", "New conversations breakdown by platform (web vs app) last 30 days"),
    ("🌍", "Top 15 seller countries by conversation volume last month"),
    ("🔄", "FTB vs Repeat buyer conversion rate weekly trend"),
    ("⏱️", "Avg seller response time per day — last 30 days"),
    ("🎯", "Custom offer orders from conversations — daily trend"),
    ("⚡", "Hourly message volume today vs 4 weeks ago"),
    ("👥", "Response rate by buyer type (ftb_buyer vs repeat_buyer) last 30 days"),
    ("📈", "Daily unique buyers and sellers in inbox — last 2 weeks"),
]


def render():
    t = get_tokens()

    if "chat" not in st.session_state:
        st.session_state.chat = []
    if "pending_question" not in st.session_state:
        st.session_state.pending_question = None
    if "saved_questions" not in st.session_state:
        st.session_state.saved_questions = []
    if "feedback" not in st.session_state:
        st.session_state.feedback = {}

    # Process pending question
    if st.session_state.pending_question:
        q = st.session_state.pending_question
        st.session_state.pending_question = None
        _ask(q)
        st.rerun()

    # Render chat history
    for idx, msg in enumerate(st.session_state.chat):
        with st.chat_message(msg["role"]):
            st.markdown(msg["text"])
            if msg.get("sql"):
                with st.expander("🔍 View generated SQL", expanded=False):
                    st.code(msg["sql"], language="sql")
            if msg.get("df") is not None and not msg["df"].empty:
                auto_chart(msg["df"], title=msg.get("title", ""))
                with st.expander("📊 View raw data", expanded=False):
                    st.dataframe(msg["df"], use_container_width=True)

            if msg["role"] == "assistant" and msg.get("df") is not None:
                _render_feedback(idx)

    # Welcome experience (no history)
    if not st.session_state.chat:
        _welcome_screen()

    # Chat input
    if user_input := st.chat_input("Ask anything about Inbox data..."):
        st.session_state.pending_question = user_input
        st.rerun()

    # Escalation
    with st.expander("💬 Stuck? Send your question to the team", expanded=False):
        _send_question_section()

    # Feedback summary
    if st.session_state.feedback:
        with st.expander(f"📊 Feedback summary ({len(st.session_state.feedback)} ratings)"):
            for msg_idx, rating in sorted(st.session_state.feedback.items()):
                q = ""
                for m in st.session_state.chat:
                    if m["role"] == "user":
                        q = m["text"]
                    if m["role"] == "assistant":
                        if str(id(m)) == str(msg_idx) or q:
                            break
                st.markdown(f"- **{rating}** — {q[:80]}")


def _welcome_screen():
    """Rich welcome experience with categorized suggestions."""
    accent = "#6c63ff"
    accent2 = "#059669"
    text_dim = "#64748b"

    st.markdown(f"""
    <div style="text-align: center; padding: 40px 20px 20px;">
        <div style="font-size: 3.5rem; margin-bottom: 12px;">🔮</div>
        <h2 style="margin: 0; font-size: 1.6rem; font-weight: 700; background: linear-gradient(135deg, {accent}, {accent2}); -webkit-background-clip: text; -webkit-text-fill-color: transparent;">
            Ask anything about Inbox
        </h2>
        <p style="color: {text_dim}; font-size: 0.95rem; margin-top: 8px; max-width: 500px; margin-left: auto; margin-right: auto;">
            I'll write the SQL, query BigQuery, and visualize the results.
            Try one of these or type your own question.
        </p>
    </div>
    """, unsafe_allow_html=True)

    # Suggestion grid
    st.markdown("#### Try asking:")
    cols = st.columns(2)
    for i, (icon, q) in enumerate(SUGGESTIONS):
        with cols[i % 2]:
            if st.button(f"{icon}  {q}", key=f"sug_{i}", use_container_width=True):
                st.session_state.pending_question = q
                st.rerun()


def _render_feedback(msg_idx: int):
    fb_key = f"fb_{msg_idx}"
    existing = st.session_state.feedback.get(msg_idx)

    if existing:
        st.caption(f"You rated this: {existing}")
    else:
        rating = st.radio(
            "Rate this answer:",
            options=[1, 2, 3, 4, 5],
            format_func=lambda x: "⭐" * x,
            horizontal=True,
            index=None,
            key=fb_key,
        )
        if rating is not None:
            st.session_state.feedback[msg_idx] = f"{'⭐' * rating} ({rating}/5)"
            st.rerun()


def _send_to_slack(question: str, urgency: str, sender: str = "") -> bool:
    if not SLACK_WEBHOOK_URL:
        return False
    from datetime import datetime
    now = datetime.now().strftime("%b %d, %H:%M")
    payload = json.dumps({
        "text": (
            f"{urgency}\n\n"
            f"*Question:* {question}\n"
            f"{'*From:* ' + sender + chr(10) if sender else ''}"
            f"*Sent:* {now}"
        ),
    }).encode("utf-8")
    req = urllib.request.Request(
        SLACK_WEBHOOK_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _send_question_section():
    st.caption("Can't find what you need? Send your question and I'll get back to you.")

    name = st.text_input("Your name", placeholder="e.g. John", key="sender_name",
                         label_visibility="collapsed")
    custom_q = st.text_input(
        "Describe your question",
        placeholder="e.g. What's the GOA split by sub-category for Pro sellers?",
        key="custom_question_input",
        label_visibility="collapsed",
    )
    urgency = st.selectbox("Priority", options=URGENCY_LEVELS, index=1, key="urgency_select")

    if st.button("📤 Send question", key="send_slack_btn", use_container_width=True):
        if not custom_q.strip():
            st.warning("Please type a question first.")
        else:
            ok = _send_to_slack(custom_q.strip(), urgency, sender=name.strip())
            if ok:
                st.session_state.saved_questions.append({
                    "question": custom_q.strip(), "urgency": urgency,
                    "sender": name.strip(),
                })
                st.success("Sent! I'll get back to you.")
            else:
                st.error("Failed to send. Try again.")


def _ask(question: str):
    st.session_state.chat.append({"role": "user", "text": question})

    sql, df, error = None, None, None

    for attempt in range(MAX_RETRIES + 1):
        try:
            sql = generate_sql(question, error_context=error or "")
            df = run_query(sql)
            error = None
            break
        except Exception as e:
            error = str(e)
            if attempt == MAX_RETRIES:
                st.session_state.chat.append({
                    "role": "assistant",
                    "text": f"Could not generate a working query after "
                            f"{MAX_RETRIES + 1} attempts.\n\n**Error:** `{error}`",
                    "sql": sql,
                    "df": None,
                })
                return

    n = len(df) if df is not None else 0
    ncols = len(df.columns) if df is not None else 0
    summary = f"**{n:,} rows** × {ncols} columns" if n else "No results."

    st.session_state.chat.append({
        "role": "assistant",
        "text": summary,
        "sql": sql,
        "df": df,
        "title": question,
    })
