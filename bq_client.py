import streamlit as st
from google.cloud import bigquery
from google.oauth2 import service_account
import google.auth
import pandas as pd

PROJECT_ID = "fiverr-bq-analyst-adhoc-prod"


@st.cache_resource
def get_client():
    try:
        if "gcp_service_account" in st.secrets:
            credentials = service_account.Credentials.from_service_account_info(
                st.secrets["gcp_service_account"]
            )
            return bigquery.Client(credentials=credentials, project=PROJECT_ID)
    except Exception:
        pass
    credentials, _ = google.auth.default()
    return bigquery.Client(credentials=credentials, project=PROJECT_ID)


def run_query(sql: str) -> pd.DataFrame:
    client = get_client()
    return client.query(sql).to_dataframe()
