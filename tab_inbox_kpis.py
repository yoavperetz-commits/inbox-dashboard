import streamlit as st
import pandas as pd
from bq_client import run_query
from queries import build_inbox_kpis
from filters import render_filters, build_where_clauses, filters_cache_key, build_sp_sql
from ui_components import (
    counter_card, counter_card_pct, trend_chart, sql_badge, PALETTE,
)


def render():
    col_r, _ = st.columns([1, 5])
    with col_r:
        if st.button("🔄 Refresh", key="kpi_refresh"):
            for k in list(st.session_state.keys()):
                if k.startswith("_kpi_"):
                    del st.session_state[k]

    # ── Filters ─────────────────────────────────────────────────
    flt = render_filters("kpi")
    extra = build_where_clauses(flt)
    sp_cte, sp_join = build_sp_sql(flt)
    kpi_sql = build_inbox_kpis(extra, flt.get("date_from"), flt.get("date_to"),
                               sp_cte=sp_cte, sp_join=sp_join)
    cache_key = f"_kpi_daily__{filters_cache_key(flt)}"

    if cache_key not in st.session_state:
        try:
            with st.spinner("Loading KPI data..."):
                st.session_state[cache_key] = run_query(kpi_sql)
        except Exception as e:
            st.error(f"Query failed: {e}")
            return

    df = st.session_state[cache_key]
    if df.empty:
        st.info("No data for selected filters.")
        return

    last30 = df[df["date"] >= df["date"].max() - pd.Timedelta(days=30)].copy()
    cutoff = pd.Timestamp.now().normalize() - pd.Timedelta(days=14)
    last30["is_settled"] = last30["date"] <= cutoff
    settled = last30[last30["is_settled"]].copy()

    latest_date = last30["date"].max().strftime("%b %d") if not last30.empty else "—"
    settled_date = settled["date"].max().strftime("%b %d") if not settled.empty else "—"

    def _same_day_avg(frame, ref_date):
        ref_date = pd.Timestamp(ref_date)
        dow = ref_date.dayofweek
        same_day = frame[(pd.to_datetime(frame["date"]).dt.dayofweek == dow) & (frame["date"] < ref_date)]
        return same_day.tail(4).mean(numeric_only=True) if not same_day.empty else frame.mean(numeric_only=True)

    def _spark(frame, col):
        return frame[col].tail(14).tolist() if col in frame.columns else []

    # ── Volume cards ────────────────────────────────────────────
    st.markdown(f"##### Volume — up to {latest_date}")
    if not last30.empty:
        latest = last30.iloc[-1]
        avg = _same_day_avg(last30, last30["date"].max())

        vol = [
            ("New Conversations", "total_new_conversations", PALETTE["primary"]),
            ("Unique Buyers", "unique_buyers", PALETTE["cyan"]),
            ("Unique Sellers", "unique_sellers", PALETTE["purple"]),
            ("FTB Conversations", "ftb_conversations", PALETTE["amber"]),
        ]
        cols = st.columns(4)
        for col, (label, field, color) in zip(cols, vol):
            cur = latest.get(field, 0)
            bl = avg.get(field, 0)
            pct = (cur - bl) / bl * 100 if bl else 0
            with col:
                counter_card(label, int(cur), pct, _spark(last30, field), color)

    sql_badge(kpi_sql)

    # ── Rate cards ──────────────────────────────────────────────
    st.markdown(f"##### Rates — settled up to {settled_date}")
    if not settled.empty:
        latest_r = settled.iloc[-1]
        avg_r = _same_day_avg(settled, settled["date"].max())

        rates = [
            ("Response Rate", "response_rate_pct", PALETTE["green"]),
            ("Conversion Rate", "conversion_rate_pct", PALETTE["red"]),
            ("Avg Response Time", "avg_seller_response_time_min", PALETTE["purple"]),
            ("CO Orders", "co_orders_from_conversations", PALETTE["primary"]),
        ]
        cols = st.columns(4)
        for col, (label, field, color) in zip(cols, rates):
            cur = latest_r.get(field, 0)
            bl = avg_r.get(field, 0)
            if "pct" in field:
                pct = cur - bl  # percentage point diff
                with col:
                    counter_card_pct(label, float(cur), pct, _spark(settled, field), color)
            elif "min" in field:
                pct = (cur - bl) / bl * 100 if bl else 0
                with col:
                    counter_card_pct(label, float(cur), pct, _spark(settled, field), color)
            else:
                pct = (cur - bl) / bl * 100 if bl else 0
                with col:
                    counter_card(label, int(cur), pct, _spark(settled, field), color)

    st.divider()

    # ── Volume trends ───────────────────────────────────────────
    st.markdown("##### Volume Trends")
    c1, c2 = st.columns(2)
    with c1:
        trend_chart(last30, "date", "total_new_conversations", "New Conversations / Day",
                    PALETTE["primary"], "", "kpi_nc")
    with c2:
        trend_chart(last30, "date", "ftb_conversations", "FTB Conversations",
                    PALETTE["amber"], "", "kpi_ftb")

    c3, c4 = st.columns(2)
    with c3:
        trend_chart(last30, "date", "unique_buyers", "Unique Buyers / Day",
                    PALETTE["cyan"], "", "kpi_buy")
    with c4:
        trend_chart(last30, "date", "unique_sellers", "Unique Sellers / Day",
                    PALETTE["purple"], "", "kpi_sel")

    st.divider()

    # ── Rate trends ─────────────────────────────────────────────
    st.markdown("##### Rate Trends (settled)")
    c5, c6 = st.columns(2)
    with c5:
        trend_chart(settled, "date", "response_rate_pct", "Response Rate %",
                    PALETTE["green"], "%", "kpi_rr")
    with c6:
        trend_chart(settled, "date", "conversion_rate_pct", "Conversion Rate %",
                    PALETTE["red"], "%", "kpi_cvr")

    c7, c8 = st.columns(2)
    with c7:
        trend_chart(settled, "date", "co_orders_from_conversations", "CO Orders",
                    PALETTE["green"], "", "kpi_co")
    with c8:
        trend_chart(settled, "date", "avg_minutes_to_convert", "Avg Min to Convert",
                    PALETTE["red"], " min", "kpi_m2c")

    st.divider()
    with st.expander("Raw daily data"):
        st.dataframe(last30.sort_values("date", ascending=False),
                     use_container_width=True, hide_index=True)
