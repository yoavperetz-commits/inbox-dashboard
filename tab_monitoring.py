import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from bq_client import run_query
from queries import HOURLY_REALTIME, DAILY_MESSAGES, EDIT_DELETE_DAILY
from queries import build_daily_conversations
from filters import render_filters, build_where_clauses, filters_cache_key, build_sp_sql
from ui_components import (
    dual_line_chart, trend_chart, sql_badge, plotly_layout, PALETTE,
)


def render():
    col_r, _ = st.columns([1, 5])
    with col_r:
        if st.button("🔄 Refresh", key="mon_refresh"):
            for k in list(st.session_state.keys()):
                if k.startswith("_mon_"):
                    del st.session_state[k]

    # ── Hourly real-time ────────────────────────────────────────
    hourly = _cached("_mon_hourly", HOURLY_REALTIME)

    st.markdown("##### Hour by Hour — Today vs 4w Baseline (UTC)")
    safe_h = max(pd.Timestamp.utcnow().hour - 2, 0)
    st.caption(f"2-hour delay for data integrity. Showing 00:00–{safe_h:02d}:00 UTC.")

    if hourly is not None and not hourly.empty:
        c1, c2 = st.columns(2)
        with c1:
            dual_line_chart(hourly, "hour_label", "today_new_conversations",
                            "baseline_new_conversations", "New Conversations / Hour", "mon_nc")
            sql_badge(HOURLY_REALTIME)
        with c2:
            dual_line_chart(hourly, "hour_label", "today_messages",
                            "baseline_messages", "Messages / Hour", "mon_msg")
            sql_badge(HOURLY_REALTIME)

        c3, c4 = st.columns(2)
        with c3:
            dual_line_chart(hourly, "hour_label", "today_conversations",
                            "baseline_conversations", "Active Conversations / Hour", "mon_ac")
            sql_badge(HOURLY_REALTIME)
        with c4:
            dual_line_chart(hourly, "hour_label", "today_senders",
                            "baseline_senders", "Unique Senders / Hour", "mon_snd")
            sql_badge(HOURLY_REALTIME)
    else:
        st.info("No real-time data yet for today.")

    st.divider()

    # ── Daily trend (30 days) ───────────────────────────────────
    st.markdown("##### Daily Trend — Last 30 Days (UTC)")
    st.caption("2-day delay. Today excluded.")
    daily = _cached("_mon_daily_msg", DAILY_MESSAGES)

    if daily is not None and not daily.empty:
        c1, c2 = st.columns(2)
        with c1:
            dual_line_chart(daily, "date", "active_conversations", "baseline_conversations",
                            "Conversations vs Baseline", "mon_conv_d")
            sql_badge(DAILY_MESSAGES)
        with c2:
            dual_line_chart(daily, "date", "total_messages", "baseline_messages",
                            "Messages vs Baseline", "mon_msg_d")
            sql_badge(DAILY_MESSAGES)

    st.divider()

    # ── Conversation health (filtered) ──────────────────────────
    st.markdown("##### Conversation Health — Settled Data (UTC)")
    st.caption("14-day attribution. Filter by buyer type, platform, date range.")

    flt = render_filters("mon_conv")
    extra = build_where_clauses(flt)
    sp_cte, sp_join = build_sp_sql(flt)
    conv_sql = build_daily_conversations(extra, flt.get("date_from"), flt.get("date_to"),
                                         sp_cte=sp_cte, sp_join=sp_join)
    cache_key = f"_mon_daily_conv__{filters_cache_key(flt)}"
    daily_conv = _cached(cache_key, conv_sql)

    if daily_conv is not None and not daily_conv.empty:
        c1, c2 = st.columns(2)
        with c1:
            trend_chart(daily_conv, "date", "new_conversations",
                        "New Conversations / Day", PALETTE["primary"], "", "mon_new")
            sql_badge(conv_sql)
        with c2:
            trend_chart(daily_conv, "date", "conversion_rate_pct",
                        "Conversion Rate %", PALETTE["red"], "%", "mon_cvr")
            sql_badge(conv_sql)

        c3, c4 = st.columns(2)
        with c3:
            trend_chart(daily_conv, "date", "response_rate_pct",
                        "Response Rate %", PALETTE["green"], "%", "mon_rr")
            sql_badge(conv_sql)
        with c4:
            trend_chart(daily_conv, "date", "avg_response_time_min",
                        "Avg Response Time (min)", PALETTE["purple"], "min", "mon_rt")
            sql_badge(conv_sql)

    st.divider()

    # ── Edit & Delete ───────────────────────────────────────────
    st.markdown("##### Edit & Delete — Message Changes (UTC)")
    edit_del = _cached("_mon_edit_del", EDIT_DELETE_DAILY)

    if edit_del is not None and not edit_del.empty:
        c1, c2 = st.columns(2)
        with c1:
            fig = go.Figure()
            fig.add_trace(go.Bar(x=edit_del["date"], y=edit_del["edited_messages"],
                                 name="Edited", marker_color=PALETTE["amber"], marker_line_width=0))
            fig.add_trace(go.Bar(x=edit_del["date"], y=edit_del["deleted_messages"],
                                 name="Deleted", marker_color=PALETTE["red"], marker_line_width=0))
            fig.update_layout(**plotly_layout("Edited vs Deleted", 300, barmode="stack"))
            st.plotly_chart(fig, use_container_width=True, key="mon_ed_stack")
            sql_badge(EDIT_DELETE_DAILY)
        with c2:
            trend_chart(edit_del, "date", "total_changed",
                        "Total Changed / Day", PALETTE["purple"], "", "mon_ed_total")
            sql_badge(EDIT_DELETE_DAILY)


def _cached(key, sql):
    if key not in st.session_state:
        try:
            st.session_state[key] = run_query(sql)
        except Exception as e:
            st.error(f"Query failed: {e}")
            return None
    return st.session_state[key]
