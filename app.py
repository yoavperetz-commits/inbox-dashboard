import streamlit as st

st.set_page_config(
    page_title="Inbox Analytics",
    page_icon="📬",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Design tokens (light only) ─────────────────────────────────
st.session_state._theme_tokens = {"dark": False}

# ── CSS ─────────────────────────────────────────────────────────
st.markdown("""
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
    /* ── Base ── */
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"],
    [data-testid="stMainBlockContainer"], [data-testid="stHeader"] {
        background: #f8fafc !important;
        font-family: 'Inter', -apple-system, sans-serif !important;
    }
    .block-container { padding-top: 1.2rem; max-width: 1380px; }
    h1, h2, h3 { color: #0f172a !important; font-family: 'Inter' !important; letter-spacing: -0.02em; }
    [data-testid="stMarkdownContainer"] p,
    [data-testid="stCaptionContainer"] span,
    label { color: #334155 !important; }

    /* ── Tabs ── */
    div[data-testid="stTabs"] {
        background: white;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 5px;
        margin-bottom: 1.2rem;
        box-shadow: 0 1px 3px rgba(0,0,0,0.03);
    }
    div[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: 2px; background: transparent; }
    div[data-testid="stTabs"] button[data-baseweb="tab"] {
        font-family: 'Inter'; font-size: 0.88rem; font-weight: 600;
        padding: 10px 22px; border-radius: 10px; border: none;
        color: #64748b !important; background: transparent;
        transition: all 0.2s ease;
    }
    div[data-testid="stTabs"] button[data-baseweb="tab"]:hover {
        background: #f8fafc; color: #334155 !important;
    }
    div[data-testid="stTabs"] button[aria-selected="true"] {
        background: #6c63ff !important; color: white !important;
        box-shadow: 0 2px 8px rgba(108,99,255,0.25);
    }
    div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
    div[data-testid="stTabs"] [data-baseweb="tab-border"] { display: none; }

    /* ── Metric cards ── */
    [data-testid="stMetric"] {
        background: white;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    [data-testid="stMetricLabel"] p { font-size: 0.75rem; font-weight: 600; color: #94a3b8 !important; text-transform: uppercase; letter-spacing: 0.05em; }
    [data-testid="stMetricValue"] div { font-size: 1.5rem; font-weight: 800; color: #0f172a !important; }

    /* ── Buttons ── */
    .stButton button {
        border-radius: 10px; font-family: 'Inter'; font-weight: 600;
        font-size: 0.82rem; border: 1px solid #e2e8f0; background: white;
        color: #334155 !important; box-shadow: 0 1px 2px rgba(0,0,0,0.04);
        transition: all 0.15s ease;
    }
    .stButton button:hover {
        border-color: #c7d2fe; box-shadow: 0 2px 8px rgba(108,99,255,0.1);
    }

    /* Suggestion chips */
    div[data-testid="stHorizontalBlock"] .stButton button {
        font-size: 0.8rem; padding: 10px 16px; text-align: left;
    }

    /* ── Charts ── */
    [data-testid="stPlotlyChart"] {
        background: white;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 8px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }

    /* ── Chat ── */
    .stChatMessage {
        border-radius: 14px;
        border: 1px solid #f1f5f9;
        background: white !important;
    }
    [data-testid="stChatInput"] textarea {
        border-radius: 12px !important;
        border: 1px solid #e2e8f0 !important;
        font-family: 'Inter' !important;
    }
    [data-testid="stChatInput"] textarea:focus {
        border-color: #6c63ff !important;
        box-shadow: 0 0 0 2px rgba(108,99,255,0.12) !important;
    }

    /* ── Expander ── */
    details[data-testid="stExpander"] {
        background: white; border: 1px solid #e2e8f0; border-radius: 12px;
    }

    /* ── Inputs ── */
    .stTextInput input, .stSelectbox > div, .stMultiSelect > div {
        border-radius: 10px !important; border: 1px solid #e2e8f0 !important;
        font-family: 'Inter' !important;
    }
    .stTextInput input:focus {
        border-color: #6c63ff !important;
        box-shadow: 0 0 0 2px rgba(108,99,255,0.12) !important;
    }

    /* ── Dividers ── */
    hr { margin: 1.5rem 0 !important; border: none; height: 1px; background: #e2e8f0; }

    /* ── Popover ── */
    [data-testid="stPopover"] button {
        font-size: 0.7rem; padding: 3px 10px; border-radius: 6px;
        background: #f8fafc; border: 1px solid #e2e8f0; opacity: 0.7;
    }
    [data-testid="stPopover"] button:hover { opacity: 1; border-color: #c7d2fe; }

    /* ── Code ── */
    code, .stCodeBlock { font-family: 'JetBrains Mono', monospace; font-size: 0.8rem; }

    /* ── Alerts ── */
    [data-testid="stAlert"] {
        background: white; border: 1px solid #e2e8f0; border-radius: 12px;
    }

    /* ── Dataframe ── */
    [data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; border: 1px solid #e2e8f0; }

    /* ── Header accent line ── */
    .accent-line {
        height: 3px; border-radius: 2px; margin: 6px 0 14px;
        background: linear-gradient(90deg, #6c63ff, #059669);
        box-shadow: 0 1px 6px rgba(108,99,255,0.2);
    }
</style>
""", unsafe_allow_html=True)

# ── Header ──────────────────────────────────────────────────────
st.markdown("# 📬 Inbox Analytics")
st.markdown('<div class="accent-line"></div>', unsafe_allow_html=True)

# ── Tabs — AI chat first ────────────────────────────────────────
tab_ai, tab_overview, tab_monitor, tab_kpis, tab_anomaly = st.tabs([
    "🔮  Ask Anything",
    "⚡  Overview",
    "📊  Real-Time",
    "📈  KPIs",
    "🔍  Anomaly Radar",
])

with tab_ai:
    from tab_ai_explorer import render as render_ai
    render_ai()

with tab_overview:
    from tab_overview import render as render_overview
    render_overview()

with tab_monitor:
    from tab_monitoring import render as render_monitoring
    render_monitoring()

with tab_kpis:
    from tab_inbox_kpis import render as render_kpis
    render_kpis()

with tab_anomaly:
    from tab_anomalies import render as render_anomalies
    render_anomalies()
