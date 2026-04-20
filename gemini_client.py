import streamlit as st
from google import genai
from google.genai import types
from schema_context import INBOX_SCHEMA_PROMPT

_client = None


def get_client():
    global _client
    if _client is None:
        kwargs = dict(
            vertexai=True,
            project="fiverr-bq-analyst-adhoc-prod",
            location="us-central1",
        )
        try:
            if "gcp_service_account" in st.secrets:
                from google.oauth2 import service_account
                kwargs["credentials"] = service_account.Credentials.from_service_account_info(
                    st.secrets["gcp_service_account"]
                )
        except Exception:
            pass
        _client = genai.Client(**kwargs)
    return _client


def generate_sql(user_question: str, error_context: str = "") -> str:
    prompt = user_question
    if error_context:
        prompt = (
            f"The previous SQL failed with this error:\n{error_context}\n\n"
            f"Fix the query for this question: {user_question}"
        )

    client = get_client()
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=INBOX_SCHEMA_PROMPT,
        ),
    )
    sql = response.text.strip()

    if sql.startswith("```"):
        lines = sql.split("\n")
        lines = [l for l in lines if not l.startswith("```")]
        sql = "\n".join(lines).strip()

    return sql
