"""
Overview tab — clear story in three time-framed sections:
  1. "Right now" — today's real-time volume vs baseline
  2. "Settled picture" — last settled week funnel + rates
  3. "30-day trends" — daily sparklines
Every section has explicit dates + SQL link.
"""
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from bq_client import run_query
from queries import HOURLY_REALTIME, DAILY_MESSAGES
from ui_components import (
    health_score_ring, counter_card, counter_card_pct, conversation_funnel,
    radar_chart, sparkline_grid, alert_card, fmt_number, sql_badge, PALETTE,
)

# ── Settled funnel: latest full settled week (21→14 days ago) ───
# Why 21→14: dim_conversations needs 14 days for responses and conversions
# to fully attribute. So the most recent "settled" data is 14 days ago.
# We take a full 7-day window (21→14) for a meaningful sample size.
FUNNEL_QUERY = """
SELECT
  MIN(_PARTITIONDATE) AS period_start,
  MAX(_PARTITIONDATE) AS period_end,
  COUNT(DISTINCT _PARTITIONDATE) AS days_in_window,
  COUNT(DISTINCT conversation_id) AS conversations,
  COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END) AS responded,
  COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END) AS converted,
  SUM(CASE WHEN is_converted = 1 THEN amount ELSE 0 END) AS gmv,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 1) AS response_rate,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 1) AS conversion_rate,
  ROUND(AVG(CASE WHEN responded_conversation = 1
    THEN seller_response_time_to_first_message END) / 60.0, 1) AS avg_response_time_min
FROM `fiverr-dwh-data-prod.dwh.dim_conversations`
WHERE _PARTITIONDATE BETWEEN DATE_SUB(CURRENT_DATE(), INTERVAL 21 DAY)
                         AND DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)
  AND conversation_id LIKE 'inbox%'
  AND buyer_id IS NOT NULL AND seller_id IS NOT NULL
  AND (is_spammer_sender = 0 OR is_spammer_sender IS NULL)
"""

# Baseline: same 7-day window, 4 weeks (28 days) earlier
# If funnel is 21→14 days ago, baseline is 49→42 days ago.
FUNNEL_BASELINE_QUERY = """
SELECT
  COUNT(DISTINCT conversation_id) AS conversations,
  COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END) AS responded,
  COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END) AS converted,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 1) AS response_rate,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 1) AS conversion_rate,
  ROUND(AVG(CASE WHEN responded_conversation = 1
    THEN seller_response_time_to_first_message END) / 60.0, 1) AS avg_response_time_min
FROM `fiverr-dwh-data-prod.dwh.dim_conversations`
WHERE _PARTITIONDATE BETWEEN DATE_SUB(CURRENT_DATE(), INTERVAL 49 DAY)
                         AND DATE_SUB(CURRENT_DATE(), INTERVAL 42 DAY)
  AND conversation_id LIKE 'inbox%'
  AND buyer_id IS NOT NULL AND seller_id IS NOT NULL
  AND (is_spammer_sender = 0 OR is_spammer_sender IS NULL)
"""


def render():
    hourly = _cached("_ov_hourly", HOURLY_REALTIME)
    daily = _cached("_ov_daily", DAILY_MESSAGES)
    funnel = _cached("_ov_funnel", FUNNEL_QUERY)
    funnel_bl = _cached("_ov_funnel_bl", FUNNEL_BASELINE_QUERY)

    today_str = datetime.utcnow().strftime("%b %d, %Y")
    safe_h = max(pd.Timestamp.utcnow().hour - 2, 0)
    settled_end = (datetime.utcnow() - timedelta(days=14)).strftime("%b %d")
    settled_start = (datetime.utcnow() - timedelta(days=21)).strftime("%b %d")
    bl_end = (datetime.utcnow() - timedelta(days=42)).strftime("%b %d")
    bl_start = (datetime.utcnow() - timedelta(days=49)).strftime("%b %d")

    # ════════════════════════════════════════════════════════════
    # SECTION 1: RIGHT NOW
    # ════════════════════════════════════════════════════════════
    c_title, c_sql = st.columns([8, 1])
    with c_title:
        st.markdown(f"### ⚡ Right Now — Today {today_str}")
    with c_sql:
        sql_badge(HOURLY_REALTIME)

    st.caption(
        f"**Source:** `stg_messages` (real-time staging table). "
        f"**Window:** today 00:00–{safe_h:02d}:00 UTC (2-hour delay for data integrity). "
        f"**Baseline:** same hours averaged over the last 4 same-weekdays."
    )

    if hourly is not None and not hourly.empty:
        col_ring, col_cards = st.columns([1, 3])

        with col_ring:
            score = _compute_health_score(hourly, funnel, funnel_bl)
            health_score_ring(score)
            with st.expander("How is this calculated?"):
                st.markdown(
                    "**Health Score (0–100):**\n"
                    "- **40pts** — Volume: how close today's message volume is to baseline. "
                    "Within 15% = full marks. Loses 2pts per % deviation.\n"
                    "- **30pts** — Response rate: settled response rate vs 4w ago. "
                    "Loses 3pts per percentage-point deviation.\n"
                    "- **30pts** — Conversion rate: settled conversion rate vs 4w ago. "
                    "Loses 5pts per percentage-point deviation."
                )

        with col_cards:
            _today_cards(hourly)

        st.markdown("")
        _radar_section(hourly, safe_h)
        _anomaly_alerts(hourly)
    else:
        st.info("No real-time data yet for today.")

    st.divider()

    # ════════════════════════════════════════════════════════════
    # SECTION 2: SETTLED PICTURE
    # ════════════════════════════════════════════════════════════
    c_title2, c_sql2 = st.columns([8, 1])
    with c_title2:
        st.markdown(f"### 📊 Settled Picture — {settled_start} to {settled_end}")
    with c_sql2:
        sql_badge(FUNNEL_QUERY)

    st.caption(
        f"**Source:** `dim_conversations` (one row per new conversation on creation date). "
        f"**Window:** {settled_start}–{settled_end} (7 days, fully settled with 14-day attribution). "
        f"**Baseline:** {bl_start}–{bl_end} (same 7-day window, 4 weeks earlier)."
    )

    with st.expander("What do these metrics mean?"):
        st.markdown(
            "- **Conversations** — count of new inbox conversations created in the window. "
            "A conversation = first message from buyer to seller.\n"
            "- **Responded** — conversations where the seller sent at least one reply. "
            "Response rate = responded / conversations.\n"
            "- **Converted to Order** — conversations that led to an order within 14 days. "
            "Conversion rate = converted / conversations. This is why we need 14 days to settle.\n"
            "- **GMV** — total order value ($) from converted conversations.\n"
            "- **Response Rate** — % of conversations where the seller responded. "
            "Delta shown in **pp** (percentage points) vs baseline.\n"
            "- **Conversion Rate** — % of conversations that became orders. Delta in pp.\n"
            "- **Avg Response Time** — average time (minutes) for seller's first reply, "
            "only for conversations where the seller did respond."
        )

    if funnel is not None and not funnel.empty:
        row = funnel.iloc[0]
        bl_row = funnel_bl.iloc[0] if (funnel_bl is not None and not funnel_bl.empty) else None

        conversation_funnel(
            conversations=int(row["conversations"]),
            responded=int(row["responded"]),
            converted=int(row["converted"]),
            orders_value=float(row.get("gmv", 0)),
        )

        st.markdown("")

        if bl_row is not None:
            cols = st.columns(3)
            with cols[0]:
                rr = float(row.get("response_rate", 0))
                rr_bl = float(bl_row.get("response_rate", 0))
                counter_card_pct("Response Rate", rr, rr - rr_bl, color=PALETTE["green"])
            with cols[1]:
                cr = float(row.get("conversion_rate", 0))
                cr_bl = float(bl_row.get("conversion_rate", 0))
                counter_card_pct("Conversion Rate", cr, cr - cr_bl, color=PALETTE["cyan"])
            with cols[2]:
                rt = float(row.get("avg_response_time_min", 0))
                rt_bl = float(bl_row.get("avg_response_time_min", 0))
                # Use counter_card (integer style) since this is minutes, not %
                counter_card("Avg Response Time (min)", int(rt),
                             (rt - rt_bl) / rt_bl * 100 if rt_bl else 0,
                             color=PALETTE["purple"])

        # Show baseline comparison
        if bl_row is not None:
            with st.expander("Baseline comparison detail"):
                bl_data = {
                    "Metric": ["Conversations", "Responded", "Converted", "Response Rate", "Conversion Rate", "Avg Response Time"],
                    f"Current ({settled_start}–{settled_end})": [
                        f"{int(row['conversations']):,}",
                        f"{int(row['responded']):,}",
                        f"{int(row['converted']):,}",
                        f"{row['response_rate']}%",
                        f"{row['conversion_rate']}%",
                        f"{row['avg_response_time_min']} min",
                    ],
                    f"Baseline ({bl_start}–{bl_end})": [
                        f"{int(bl_row['conversations']):,}",
                        f"{int(bl_row['responded']):,}",
                        f"{int(bl_row['converted']):,}",
                        f"{bl_row['response_rate']}%",
                        f"{bl_row['conversion_rate']}%",
                        f"{bl_row['avg_response_time_min']} min",
                    ],
                }
                st.dataframe(pd.DataFrame(bl_data), use_container_width=True, hide_index=True)
                sql_badge(FUNNEL_BASELINE_QUERY)
    else:
        st.info("Loading settled data...")

    st.divider()

    # ════════════════════════════════════════════════════════════
    # SECTION 3: 30-DAY TRENDS
    # ════════════════════════════════════════════════════════════
    if daily is not None and not daily.empty:
        trend_start = daily["date"].min().strftime("%b %d")
        trend_end = daily["date"].max().strftime("%b %d")

        c_title3, c_sql3 = st.columns([8, 1])
        with c_title3:
            st.markdown(f"### 📈 30-Day Trends — {trend_start} to {trend_end}")
        with c_sql3:
            sql_badge(DAILY_MESSAGES)

        st.caption(
            f"**Source:** `dim_messages` (individual message records). "
            f"**Window:** last 30 days (2-day ETL delay, today excluded). "
            f"**Baseline:** each day's value compared to same-weekday average of prior 4 weeks."
        )
        _sparkline_section(daily)


# ── Internal helpers ────────────────────────────────────────────

def _cached(key, sql):
    if key not in st.session_state:
        try:
            st.session_state[key] = run_query(sql)
        except Exception as e:
            st.error(f"Query failed: {e}")
            return None
    return st.session_state[key]


def _compute_health_score(hourly, funnel, funnel_bl) -> int:
    score = 0
    if hourly is not None and not hourly.empty:
        t_msg = hourly["today_messages"].sum()
        b_msg = hourly["baseline_messages"].sum()
        if b_msg > 0:
            vol_pct = abs(t_msg - b_msg) / b_msg * 100
            score += max(0, 40 - vol_pct * 2)

    if funnel is not None and not funnel.empty and funnel_bl is not None and not funnel_bl.empty:
        f = funnel.iloc[0]
        bl = funnel_bl.iloc[0]
        rr_diff = abs(float(f.get("response_rate", 0)) - float(bl.get("response_rate", 0)))
        cr_diff = abs(float(f.get("conversion_rate", 0)) - float(bl.get("conversion_rate", 0)))
        score += max(0, 30 - rr_diff * 3)
        score += max(0, 30 - cr_diff * 5)

    return max(0, min(100, int(score)))


def _today_cards(hourly):
    cards = [
        ("New Conversations", "today_new_conversations", "baseline_new_conversations", PALETTE["primary"]),
        ("Messages", "today_messages", "baseline_messages", PALETTE["green"]),
        ("Active Conversations", "today_conversations", "baseline_conversations", PALETTE["cyan"]),
        ("Unique Senders", "today_senders", "baseline_senders", PALETTE["purple"]),
    ]
    cols = st.columns(4)
    for col, (label, t_col, b_col, color) in zip(cols, cards):
        t_val = int(hourly[t_col].sum()) if t_col in hourly.columns else 0
        b_val = int(hourly[b_col].sum()) if b_col in hourly.columns else 0
        pct = (t_val - b_val) / b_val * 100 if b_val else 0
        spark = hourly[t_col].tolist() if t_col in hourly.columns else []
        with col:
            counter_card(label, t_val, pct, spark, color)


def _radar_section(hourly, safe_h):
    metrics, baselines = {}, {}
    pairs = [
        ("Messages", "today_messages", "baseline_messages"),
        ("Conversations", "today_conversations", "baseline_conversations"),
        ("New Conv.", "today_new_conversations", "baseline_new_conversations"),
        ("Senders", "today_senders", "baseline_senders"),
    ]
    for label, t_col, b_col in pairs:
        metrics[label] = int(hourly[t_col].sum()) if t_col in hourly.columns else 0
        baselines[label] = int(hourly[b_col].sum()) if b_col in hourly.columns else 1
    radar_chart(metrics, baselines, f"Today (00–{safe_h:02d}h UTC) vs 4-Week Baseline")


def _sparkline_section(daily):
    items = []
    metric_cfg = [
        ("Messages", "total_messages", PALETTE["primary"]),
        ("Active Conversations", "active_conversations", PALETTE["green"]),
        ("Offers Sent", "offers_sent", PALETTE["amber"]),
    ]
    for label, col, color in metric_cfg:
        if col not in daily.columns:
            continue
        vals = daily[col].tolist()
        latest = vals[-1] if vals else 0
        bl_col = f"baseline_{col.split('_', 1)[-1] if '_' in col else col}"
        bl = daily[bl_col].tolist()[-1] if bl_col in daily.columns else (vals[-5] if len(vals) >= 5 else latest)
        pct = (latest - bl) / bl * 100 if bl else 0
        items.append({"label": label, "value": fmt_number(latest), "sparkline": vals[-14:], "color": color, "delta": f"{pct:+.1f}%"})
    if items:
        sparkline_grid(items)


def _anomaly_alerts(hourly):
    alerts = []
    for label, t_col, b_col in [
        ("Messages", "today_messages", "baseline_messages"),
        ("Conversations", "today_conversations", "baseline_conversations"),
        ("New Conversations", "today_new_conversations", "baseline_new_conversations"),
        ("Senders", "today_senders", "baseline_senders"),
    ]:
        t_val = int(hourly[t_col].sum()) if t_col in hourly.columns else 0
        b_val = int(hourly[b_col].sum()) if b_col in hourly.columns else 0
        if b_val == 0:
            continue
        pct = (t_val - b_val) / b_val * 100
        if abs(pct) > 25:
            direction = "above" if pct > 0 else "below"
            severity = "critical" if abs(pct) > 40 else "warning"
            alerts.append((label, pct, direction, severity, t_val, b_val))

    if alerts:
        st.markdown("")
        st.markdown("##### ⚠️ Today's Alerts")
        for label, pct, direction, severity, actual, baseline in alerts:
            alert_card(
                f"{label}: {pct:+.1f}% {direction} baseline",
                f"Today so far: {actual:,} vs expected by now: {baseline:,}",
                severity,
            )
