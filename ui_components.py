"""
Shared UI components for Inbox Dashboard v2.
Health score ring, animated counters, sparkline grid, funnel, radar chart.
"""
import uuid
import math
import streamlit as st
import plotly.graph_objects as go
import pandas as pd

def _uid():
    return uuid.uuid4().hex[:6]

def get_tokens() -> dict:
    return st.session_state.get("_theme_tokens", {})

# ── Color palette ───────────────────────────────────────────────
PALETTE = {
    "primary": "#6c63ff",
    "green": "#059669",
    "red": "#e11d48",
    "amber": "#d97706",
    "cyan": "#0891b2",
    "purple": "#7c3aed",
    "pink": "#db2777",
    "blue": "#2563eb",
    "slate": "#64748b",
}
SERIES_COLORS = ["#6c63ff", "#059669", "#e11d48", "#d97706", "#0891b2", "#7c3aed"]


# ── Plotly layout ───────────────────────────────────────────────
def plotly_layout(title: str = "", height: int = 320, **overrides) -> dict:
    layout = dict(
        title=dict(text=title, font=dict(size=13, color="#334155", family="Inter")),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#64748b", size=11),
        hovermode="x unified",
        height=height,
        margin=dict(l=48, r=16, t=44, b=28),
        legend=dict(orientation="h", y=-0.15, font=dict(size=11, color="#64748b"), bgcolor="rgba(0,0,0,0)"),
        xaxis=dict(gridcolor="rgba(0,0,0,0.04)", zerolinecolor="rgba(0,0,0,0.06)", tickfont=dict(size=10, color="#94a3b8")),
        yaxis=dict(gridcolor="rgba(0,0,0,0.04)", zerolinecolor="rgba(0,0,0,0.06)", tickfont=dict(size=10, color="#94a3b8")),
        hoverlabel=dict(bgcolor="white", font_size=12, font_family="Inter", bordercolor="#e2e8f0"),
    )
    layout.update(overrides)
    return layout


# ═════════════════════════════════════════════════════════════════
# HEALTH SCORE RING
# ═════════════════════════════════════════════════════════════════
def health_score_ring(score: int, label: str = "Inbox Health"):
    """
    Big animated donut ring. score: 0-100.
    Green (80-100), Amber (50-79), Red (0-49).
    """
    if score >= 80:
        color, status = "#059669", "Healthy"
    elif score >= 50:
        color, status = "#d97706", "Needs Attention"
    else:
        color, status = "#e11d48", "Critical"

    # SVG ring
    r = 80
    circ = 2 * math.pi * r
    offset = circ * (1 - score / 100)

    st.html(f"""
    <div style="text-align:center; padding: 12px 0; font-family: Inter, -apple-system, sans-serif;">
        <svg width="200" height="200" viewBox="0 0 200 200">
            <circle cx="100" cy="100" r="{r}" fill="none" stroke="#e2e8f0" stroke-width="12"/>
            <circle cx="100" cy="100" r="{r}" fill="none" stroke="{color}" stroke-width="12"
                stroke-linecap="round"
                stroke-dasharray="{circ}" stroke-dashoffset="{offset}"
                transform="rotate(-90 100 100)"
                style="transition: stroke-dashoffset 1.2s cubic-bezier(0.4,0,0.2,1);">
                <animate attributeName="stroke-dashoffset" from="{circ}" to="{offset}" dur="1.2s"
                    calcMode="spline" keySplines="0.4 0 0.2 1" fill="freeze"/>
            </circle>
            <text x="100" y="90" text-anchor="middle" font-size="42" font-weight="800"
                fill="{color}" font-family="Inter">{score}</text>
            <text x="100" y="115" text-anchor="middle" font-size="13" font-weight="600"
                fill="#64748b" font-family="Inter">{status}</text>
        </svg>
        <div style="font-size:0.82rem; font-weight:600; color:#64748b; margin-top:4px; text-transform:uppercase; letter-spacing:0.06em;">
            {label}
        </div>
    </div>
    """)


# ═════════════════════════════════════════════════════════════════
# ANIMATED COUNTER CARD
# ═════════════════════════════════════════════════════════════════
def counter_card(label: str, value: int, delta_pct: float = 0,
                 sparkline: list = None, color: str = "#6c63ff", prefix: str = "", suffix: str = ""):
    """
    Compact metric card with animated number, delta badge, and sparkline.
    """
    if delta_pct > 2:
        delta_color, delta_icon = "#059669", "↑"
    elif delta_pct < -2:
        delta_color, delta_icon = "#e11d48", "↓"
    else:
        delta_color, delta_icon = "#64748b", "→"

    sparkline_svg = ""
    if sparkline and len(sparkline) >= 3:
        sparkline_svg = _mini_sparkline(sparkline, color, 100, 24)

    st.html(f"""
    <div style="
        background: white; border: 1px solid #e2e8f0; border-radius: 14px;
        padding: 18px 20px 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        font-family: Inter, -apple-system, sans-serif;
    ">
        <div style="display:flex; justify-content:space-between; align-items:flex-start;">
            <div>
                <div style="font-size:0.72rem; font-weight:600; text-transform:uppercase; letter-spacing:0.06em; color:#94a3b8; margin-bottom:6px;">
                    {label}
                </div>
                <div style="font-size:1.6rem; font-weight:800; color:#0f172a; letter-spacing:-0.03em; font-variant-numeric:tabular-nums; line-height:1;">
                    {prefix}{value:,}{suffix}
                </div>
                <div style="margin-top:6px;">
                    <span style="display:inline-block; font-size:0.75rem; font-weight:700; color:{delta_color}; background:{_hex_to_rgba(delta_color, 0.1)}; padding:2px 8px; border-radius:6px;">
                        {delta_icon} {delta_pct:+.1f}%
                    </span>
                    <span style="font-size:0.7rem; color:#94a3b8; margin-left:4px;">vs 4w avg</span>
                </div>
            </div>
            <div style="margin-top:8px;">{sparkline_svg}</div>
        </div>
    </div>
    """)


def counter_card_pct(label: str, value: float, delta_pct: float = 0,
                     sparkline: list = None, color: str = "#6c63ff"):
    """Same as counter_card but for percentage values."""
    if delta_pct > 2:
        delta_color, delta_icon = "#059669", "↑"
    elif delta_pct < -2:
        delta_color, delta_icon = "#e11d48", "↓"
    else:
        delta_color, delta_icon = "#64748b", "→"

    sparkline_svg = ""
    if sparkline and len(sparkline) >= 3:
        sparkline_svg = _mini_sparkline(sparkline, color, 100, 24)

    st.html(f"""
    <div style="
        background: white; border: 1px solid #e2e8f0; border-radius: 14px;
        padding: 18px 20px 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        font-family: Inter, -apple-system, sans-serif;
    ">
        <div style="display:flex; justify-content:space-between; align-items:flex-start;">
            <div>
                <div style="font-size:0.72rem; font-weight:600; text-transform:uppercase; letter-spacing:0.06em; color:#94a3b8; margin-bottom:6px;">
                    {label}
                </div>
                <div style="font-size:1.6rem; font-weight:800; color:#0f172a; letter-spacing:-0.03em; font-variant-numeric:tabular-nums; line-height:1;">
                    {value:.1f}%
                </div>
                <div style="margin-top:6px;">
                    <span style="display:inline-block; font-size:0.75rem; font-weight:700; color:{delta_color}; background:{_hex_to_rgba(delta_color, 0.1)}; padding:2px 8px; border-radius:6px;">
                        {delta_icon} {delta_pct:+.1f}pp
                    </span>
                    <span style="font-size:0.7rem; color:#94a3b8; margin-left:4px;">vs 4w avg</span>
                </div>
            </div>
            <div style="margin-top:8px;">{sparkline_svg}</div>
        </div>
    </div>
    """)


# ═════════════════════════════════════════════════════════════════
# CONVERSATION FUNNEL
# ═════════════════════════════════════════════════════════════════
def conversation_funnel(conversations: int, responded: int, converted: int, orders_value: float = 0):
    """Horizontal funnel: Conversations → Responses → Conversions → Revenue."""
    resp_rate = responded / conversations * 100 if conversations else 0
    conv_rate = converted / conversations * 100 if conversations else 0

    steps = [
        ("Conversations", conversations, "#6c63ff", "100%"),
        ("Responded", responded, "#0891b2", f"{resp_rate:.1f}%"),
        ("Converted to Order", converted, "#059669", f"{conv_rate:.1f}%"),
    ]

    bars_html = ""
    max_val = conversations if conversations else 1
    for label, val, color, rate in steps:
        width_pct = max(val / max_val * 100, 4)
        bars_html += f"""
        <div style="margin-bottom:12px;">
            <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
                <span style="font-size:0.78rem; font-weight:600; color:#334155;">{label}</span>
                <span style="font-size:0.78rem; font-weight:700; color:{color};">{val:,} <span style="color:#94a3b8; font-weight:500;">({rate})</span></span>
            </div>
            <div style="background:#f1f5f9; border-radius:8px; height:28px; overflow:hidden;">
                <div style="
                    width:{width_pct}%; height:100%; border-radius:8px;
                    background: linear-gradient(90deg, {color}, {_hex_to_rgba(color, 0.8)});
                    transition: width 0.8s cubic-bezier(0.4,0,0.2,1);
                "></div>
            </div>
        </div>
        """

    if orders_value > 0:
        bars_html += f"""
        <div style="text-align:right; margin-top:4px;">
            <span style="font-size:0.82rem; font-weight:700; color:#059669;">
                ${orders_value:,.0f} GMV from conversations
            </span>
        </div>
        """

    st.html(f"""
    <div style="
        background: white;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 20px 24px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        font-family: Inter, -apple-system, sans-serif;
    ">
        <div style="font-size:0.82rem; font-weight:700; color:#334155; margin-bottom:14px; text-transform:uppercase; letter-spacing:0.04em;">
            Conversation Funnel (settled data)
        </div>
        {bars_html}
    </div>
    """)


# ═════════════════════════════════════════════════════════════════
# RADAR / SPIDER CHART
# ═════════════════════════════════════════════════════════════════
def radar_chart(metrics: dict, baselines: dict, title: str = "Metrics vs Baseline"):
    """
    Radar chart: actual values overlaid on baseline.
    metrics: {"Messages": 120000, "Conversations": 45000, ...}
    baselines: same keys, baseline values.
    """
    labels = list(metrics.keys())
    # Normalize to % of baseline
    actual_pct = []
    baseline_pct = []
    for label in labels:
        b = baselines.get(label, 1)
        a = metrics.get(label, 0)
        actual_pct.append(a / b * 100 if b else 100)
        baseline_pct.append(100)

    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=baseline_pct + [baseline_pct[0]],
        theta=labels + [labels[0]],
        fill="toself",
        fillcolor="rgba(148,163,184,0.08)",
        line=dict(color="#94a3b8", width=1.5, dash="dot"),
        name="Baseline (100%)",
    ))
    fig.add_trace(go.Scatterpolar(
        r=actual_pct + [actual_pct[0]],
        theta=labels + [labels[0]],
        fill="toself",
        fillcolor="rgba(108,99,255,0.1)",
        line=dict(color="#6c63ff", width=2.5),
        name="Actual",
        text=[f"{v:.0f}%" for v in actual_pct] + [f"{actual_pct[0]:.0f}%"],
        hovertemplate="%{theta}: %{r:.0f}% of baseline<extra></extra>",
    ))

    fig.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, max(max(actual_pct), 100) * 1.15],
                            gridcolor="rgba(0,0,0,0.04)", tickfont=dict(size=9, color="#94a3b8")),
            angularaxis=dict(tickfont=dict(size=11, color="#334155", family="Inter")),
            bgcolor="rgba(0,0,0,0)",
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter", color="#64748b"),
        showlegend=True,
        legend=dict(orientation="h", y=-0.05, font=dict(size=11)),
        title=dict(text=title, font=dict(size=13, color="#334155")),
        height=380,
        margin=dict(l=60, r=60, t=50, b=40),
    )
    st.plotly_chart(fig, use_container_width=True, key=f"radar_{_uid()}")


# ═════════════════════════════════════════════════════════════════
# SPARKLINE GRID
# ═════════════════════════════════════════════════════════════════
def sparkline_grid(items: list):
    """
    Compact grid of mini-metrics with sparklines.
    items: [{"label": "Messages", "value": "1.2M", "sparkline": [...], "color": "#6c63ff", "delta": "+5.2%"}, ...]
    """
    cells_html = ""
    for item in items:
        spark_svg = _mini_sparkline(item.get("sparkline", []), item.get("color", "#6c63ff"), 80, 20)
        delta = item.get("delta", "")
        delta_color = "#059669" if delta.startswith("+") else "#e11d48" if delta.startswith("-") else "#64748b"

        cells_html += f"""
        <div style="
            background: white;
            border: 1px solid #f1f5f9;
            border-radius: 10px;
            padding: 12px 14px;
            min-width: 0;
        ">
            <div style="font-size:0.65rem; font-weight:600; text-transform:uppercase; letter-spacing:0.06em; color:#94a3b8; margin-bottom:4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                {item['label']}
            </div>
            <div style="display:flex; justify-content:space-between; align-items:flex-end;">
                <div>
                    <span style="font-size:1.1rem; font-weight:800; color:#0f172a;">{item['value']}</span>
                    <span style="font-size:0.65rem; font-weight:700; color:{delta_color}; margin-left:4px;">{delta}</span>
                </div>
                <div>{spark_svg}</div>
            </div>
        </div>
        """

    st.html(f"""
    <div style="
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
        gap: 8px; margin: 8px 0;
        font-family: Inter, -apple-system, sans-serif;
    ">
        {cells_html}
    </div>
    """)


# ═════════════════════════════════════════════════════════════════
# ALERT CARD
# ═════════════════════════════════════════════════════════════════
def alert_card(title: str, detail: str, severity: str = "warning"):
    """severity: 'critical', 'warning', 'info'."""
    cfg = {
        "critical": ("#e11d48", "#fef2f2", "🚨"),
        "warning": ("#d97706", "#fffbeb", "⚠️"),
        "info": ("#0891b2", "#ecfeff", "ℹ️"),
    }
    color, bg, icon = cfg.get(severity, cfg["info"])

    st.html(f"""
    <div style="
        background: {bg}; border-left: 4px solid {color}; border-radius: 10px;
        padding: 12px 16px; margin-bottom: 8px;
        font-family: Inter, -apple-system, sans-serif;
    ">
        <div style="font-weight:700; font-size:0.85rem; color:{color};">{icon} {title}</div>
        <div style="font-size:0.78rem; color:#64748b; margin-top:2px;">{detail}</div>
    </div>
    """)


# ═════════════════════════════════════════════════════════════════
# DUAL-LINE & TREND CHARTS
# ═════════════════════════════════════════════════════════════════
def dual_line_chart(df, x, y_today, y_baseline, title, key,
                    height=300, today_label="Actual", baseline_label="4w Avg"):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df[x], y=df[y_today], mode="lines+markers",
                             name=today_label, line=dict(color="#6c63ff", width=2.5), marker=dict(size=4)))
    fig.add_trace(go.Scatter(x=df[x], y=df[y_baseline], mode="lines",
                             name=baseline_label, line=dict(color="#cbd5e1", width=2, dash="dot")))
    fig.update_layout(**plotly_layout(title, height))
    st.plotly_chart(fig, use_container_width=True, key=f"{key}_{_uid()}")


def trend_chart(df, x, y, title, color="#6c63ff", unit="", key="", height=280):
    if y not in df.columns:
        return
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df[x], y=df[y], mode="lines+markers",
                             line=dict(color=color, width=2.5), marker=dict(size=4),
                             hovertemplate=f"%{{y:,.1f}}{unit}<extra></extra>",
                             fill="tozeroy", fillcolor=_hex_to_rgba(color, 0.05)))
    fig.update_layout(**plotly_layout(title, height, yaxis_title=unit.strip() if unit else None))
    st.plotly_chart(fig, use_container_width=True, key=f"{key}_{_uid()}")


# ═════════════════════════════════════════════════════════════════
# SQL BADGE
# ═════════════════════════════════════════════════════════════════
def sql_badge(query: str):
    with st.popover("🛢️ SQL", use_container_width=False):
        st.code(query, language="sql")


# ═════════════════════════════════════════════════════════════════
# HELPERS
# ═════════════════════════════════════════════════════════════════
def _hex_to_rgba(hex_color: str, alpha: float = 1.0) -> str:
    """Convert '#6c63ff' to 'rgba(108,99,255,0.05)'."""
    h = hex_color.lstrip("#")
    if len(h) == 6:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"rgba({r},{g},{b},{alpha})"
    return hex_color


def _mini_sparkline(values: list, color: str, w: int = 80, h: int = 20) -> str:
    if not values or len(values) < 2:
        return ""
    mn, mx = min(values), max(values)
    rng = mx - mn if mx != mn else 1
    pts = []
    for i, v in enumerate(values):
        x = (i / (len(values) - 1)) * w
        y = h - ((v - mn) / rng) * (h - 4) - 2
        pts.append(f"{x:.1f},{y:.1f}")
    polyline = " ".join(pts)
    gid = f"sg_{_uid()}"
    fill_pts = f"0,{h} " + polyline + f" {w},{h}"
    last_y = pts[-1].split(",")[1]
    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">
        <defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="{color}" stop-opacity="0.25"/>
            <stop offset="100%" stop-color="{color}" stop-opacity="0"/>
        </linearGradient></defs>
        <polygon points="{fill_pts}" fill="url(#{gid})"/>
        <polyline points="{polyline}" fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="{w}" cy="{last_y}" r="2" fill="{color}"/>
    </svg>"""


def fmt_number(n) -> str:
    """Format large numbers: 1234567 → '1.2M'."""
    if n is None:
        return "—"
    n = float(n)
    if abs(n) >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    if abs(n) >= 1_000:
        return f"{n/1_000:.1f}K"
    return f"{n:,.0f}"
