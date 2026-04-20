"""
Anomaly Radar — radar chart, z-score timeline, alert cards, heatmap.
Only volume metrics (no offers — needs 14-day attribution).
"""
import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from bq_client import run_query
from ui_components import (
    plotly_layout, PALETTE, radar_chart, alert_card, sql_badge,
)

ANOMALY_QUERY = """
WITH daily AS (
  SELECT DATE(msg.conversation.message.created_at) AS dt,
    EXTRACT(DAYOFWEEK FROM DATE(msg.conversation.message.created_at)) AS dow,
    COUNT(*) AS total_messages,
    COUNT(DISTINCT msg.conversation.id) AS active_conversations,
    COUNT(DISTINCT msg.conversation.message.sender_id) AS unique_senders
  FROM `fiverr-dwh-data-prod.dwh.dim_messages` msg
  WHERE _PARTITIONDATE >= DATE_SUB(CURRENT_DATE(), INTERVAL 60 DAY)
    AND _PARTITIONDATE <= DATE_SUB(CURRENT_DATE(), INTERVAL 2 DAY)
    AND (msg.is_ignored = FALSE OR msg.is_ignored IS NULL)
    AND msg.conversation.message.created_at IS NOT NULL
  GROUP BY 1, 2
),
stats AS (
  SELECT dt, dow, total_messages, active_conversations, unique_senders,
    AVG(total_messages) OVER w AS avg_messages,
    STDDEV(total_messages) OVER w AS std_messages,
    AVG(active_conversations) OVER w AS avg_conversations,
    STDDEV(active_conversations) OVER w AS std_conversations,
    AVG(unique_senders) OVER w AS avg_senders,
    STDDEV(unique_senders) OVER w AS std_senders
  FROM daily
  WINDOW w AS (PARTITION BY dow ORDER BY dt ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING)
)
SELECT dt AS date, FORMAT_DATE('%A', dt) AS weekday,
  total_messages, active_conversations, unique_senders,
  avg_messages, avg_conversations, avg_senders,
  SAFE_DIVIDE(total_messages - avg_messages, NULLIF(std_messages, 0)) AS z_messages,
  SAFE_DIVIDE(active_conversations - avg_conversations, NULLIF(std_conversations, 0)) AS z_conversations,
  SAFE_DIVIDE(unique_senders - avg_senders, NULLIF(std_senders, 0)) AS z_senders,
  ROUND(SAFE_DIVIDE(total_messages - avg_messages, avg_messages) * 100, 1) AS pct_messages,
  ROUND(SAFE_DIVIDE(active_conversations - avg_conversations, avg_conversations) * 100, 1) AS pct_conversations,
  ROUND(SAFE_DIVIDE(unique_senders - avg_senders, avg_senders) * 100, 1) AS pct_senders
FROM stats
WHERE dt >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)
ORDER BY dt
"""

HEATMAP_QUERY = """
SELECT FORMAT_DATE('%a', DATE(msg.conversation.message.created_at)) AS day_name,
  EXTRACT(DAYOFWEEK FROM DATE(msg.conversation.message.created_at)) AS dow,
  EXTRACT(HOUR FROM msg.conversation.message.created_at) AS hour,
  COUNT(*) AS message_count
FROM `fiverr-dwh-data-prod.dwh.dim_messages` msg
WHERE _PARTITIONDATE >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)
  AND _PARTITIONDATE <= DATE_SUB(CURRENT_DATE(), INTERVAL 2 DAY)
  AND (msg.is_ignored = FALSE OR msg.is_ignored IS NULL)
  AND msg.conversation.message.created_at IS NOT NULL
GROUP BY 1, 2, 3
ORDER BY 2, 3
"""

Z_THRESHOLD = 2.0
METRICS = [
    ("messages", "Messages", "z_messages", "pct_messages", "total_messages", "avg_messages", PALETTE["primary"]),
    ("conversations", "Conversations", "z_conversations", "pct_conversations", "active_conversations", "avg_conversations", PALETTE["green"]),
    ("senders", "Senders", "z_senders", "pct_senders", "unique_senders", "avg_senders", PALETTE["cyan"]),
]


def render():
    col_r, _ = st.columns([1, 5])
    with col_r:
        if st.button("🔄 Refresh", key="anom_refresh"):
            for k in list(st.session_state.keys()):
                if k.startswith("_anom_"):
                    del st.session_state[k]

    df = _cached("_anom_base", ANOMALY_QUERY)
    hm = _cached("_anom_heatmap", HEATMAP_QUERY)

    if df is None or df.empty:
        st.info("Loading anomaly data...")
        return

    # ── Row 1: Radar chart + Alert cards ────────────────────────
    col_radar, col_alerts = st.columns([1, 1])

    with col_radar:
        latest = df.iloc[-1]
        metrics = {m[1]: int(latest.get(m[4], 0)) for m in METRICS}
        baselines = {m[1]: max(int(latest.get(m[5], 1)), 1) for m in METRICS}
        radar_chart(metrics, baselines, "Latest Day vs Baseline")

    with col_alerts:
        st.markdown("##### Recent Alerts")
        _alert_section(df)

    st.divider()

    # ── Z-score timeline ────────────────────────────────────────
    st.markdown("##### Z-Score Timeline — Last 30 Days")
    st.caption("Shaded zone = anomaly (|z| > 2.0). Compared to same weekday, prior 4 weeks.")
    _zscore_chart(df)
    sql_badge(ANOMALY_QUERY)

    st.divider()

    # ── Activity heatmap ────────────────────────────────────────
    st.markdown("##### Activity Heatmap — Day x Hour (UTC)")
    st.caption("Average message volume. Spot peak hours and quiet periods.")
    if hm is not None and not hm.empty:
        _heatmap(hm)
        sql_badge(HEATMAP_QUERY)

    st.divider()

    # ── Deviation chart ─────────────────────────────────────────
    st.markdown("##### % Deviation from Baseline")
    _deviation(df)

    st.caption(
        "Only volume metrics tracked here. Offers/conversion need 14-day attribution — see **KPIs** tab."
    )


def _cached(key, sql):
    if key not in st.session_state:
        try:
            st.session_state[key] = run_query(sql)
        except Exception as e:
            st.error(f"Query failed: {e}")
            return None
    return st.session_state[key]


def _alert_section(df):
    recent = df.tail(14)
    alerts = []
    for _, row in recent.iterrows():
        for _, label, z_col, pct_col, val_col, avg_col, _ in METRICS:
            z = row.get(z_col)
            if z is not None and abs(z) > Z_THRESHOLD:
                direction = "above" if z > 0 else "below"
                alerts.append({
                    "title": f"{label}: {row.get(pct_col, 0):+.1f}% {direction} baseline",
                    "detail": f"{row['date'].strftime('%b %d') if hasattr(row['date'], 'strftime') else row['date']} ({row.get('weekday', '')}) · z={z:.1f} · {int(row.get(val_col, 0)):,} vs {int(row.get(avg_col, 0)):,}",
                    "severity": "critical" if abs(z) > 3 else "warning",
                    "z": abs(z),
                })

    if not alerts:
        alert_card("All clear", "No anomalies in the last 14 days", "info")
        return

    alerts.sort(key=lambda a: -a["z"])
    for a in alerts[:8]:
        alert_card(a["title"], a["detail"], a["severity"])
    if len(alerts) > 8:
        st.caption(f"+{len(alerts) - 8} more hidden")


def _zscore_chart(df):
    fig = go.Figure()
    for _, label, z_col, _, _, _, color in METRICS:
        if z_col not in df.columns:
            continue
        fig.add_trace(go.Scatter(
            x=df["date"], y=df[z_col], mode="lines+markers",
            name=label, line=dict(color=color, width=2), marker=dict(size=4),
            hovertemplate=f"{label}: z=%{{y:.2f}}<extra></extra>",
        ))
    z_cols = [m[2] for m in METRICS]
    z_max = max(df[z_cols].max().max() + 1, Z_THRESHOLD + 1)
    z_min = min(df[z_cols].min().min() - 1, -Z_THRESHOLD - 1)
    fig.add_hrect(y0=Z_THRESHOLD, y1=z_max, fillcolor="rgba(225,29,72,0.04)", line_width=0)
    fig.add_hrect(y0=z_min, y1=-Z_THRESHOLD, fillcolor="rgba(225,29,72,0.04)", line_width=0)
    fig.add_hline(y=Z_THRESHOLD, line=dict(color="#fca5a5", width=1, dash="dash"))
    fig.add_hline(y=-Z_THRESHOLD, line=dict(color="#fca5a5", width=1, dash="dash"))
    fig.add_hline(y=0, line=dict(color="#e2e8f0", width=1))
    layout = plotly_layout("", 360)
    layout["yaxis_title"] = "Z-Score"
    fig.update_layout(**layout)
    st.plotly_chart(fig, use_container_width=True, key="anom_z")


def _heatmap(df):
    avg_df = df.groupby(["day_name", "dow", "hour"], as_index=False)["message_count"].mean()
    avg_df["message_count"] = avg_df["message_count"].round(0)
    day_map = {1: "Sun", 2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat"}
    avg_df["day_label"] = avg_df["dow"].map(day_map)
    pivot = avg_df.pivot_table(values="message_count", index="day_label", columns="hour", aggfunc="mean").fillna(0)
    ordered = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    pivot = pivot.reindex([d for d in ordered if d in pivot.index])

    fig = go.Figure(data=go.Heatmap(
        z=pivot.values, x=[f"{h:02d}:00" for h in pivot.columns], y=pivot.index.tolist(),
        colorscale=[
            [0, "#eef2ff"], [0.25, "#c7d2fe"], [0.5, "#a5b4fc"],
            [0.75, "#818cf8"], [1.0, "#6c63ff"],
        ],
        hovertemplate="<b>%{y} %{x}</b><br>Avg: %{z:,.0f}<extra></extra>",
        colorbar=dict(thickness=10, len=0.8, tickfont=dict(size=9, color="#94a3b8")),
    ))
    layout = plotly_layout("", 300)
    layout["yaxis"] = dict(tickfont=dict(size=11, color="#64748b"), autorange="reversed")
    layout["xaxis"] = dict(tickfont=dict(size=9, color="#94a3b8"), tickangle=0)
    fig.update_layout(**layout)
    st.plotly_chart(fig, use_container_width=True, key="anom_hm")


def _deviation(df):
    fig = go.Figure()
    for _, label, _, pct_col, _, _, color in METRICS:
        if pct_col not in df.columns:
            continue
        fig.add_trace(go.Scatter(
            x=df["date"], y=df[pct_col], mode="lines", name=label,
            line=dict(color=color, width=2),
            fill="tozeroy", fillcolor=f"rgba({int(color[1:3],16)},{int(color[3:5],16)},{int(color[5:7],16)},0.05)",
            hovertemplate=f"{label}: %{{y:+.1f}}%<extra></extra>",
        ))
    fig.add_hline(y=0, line=dict(color="#e2e8f0", width=1))
    layout = plotly_layout("", 320)
    layout["yaxis_title"] = "% Change"
    fig.update_layout(**layout)
    st.plotly_chart(fig, use_container_width=True, key="anom_dev")
