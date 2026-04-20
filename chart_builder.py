import uuid
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

COLORS = ["#636EFA", "#EF553B", "#00CC96", "#AB63FA", "#FFA15A", "#19D3F3"]


def _uid():
    return uuid.uuid4().hex[:8]


def auto_chart(df: pd.DataFrame, title: str = ""):
    if df.empty:
        st.warning("No data returned.")
        return

    date_cols = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])
                 or "date" in c.lower() or "week" in c.lower()
                 or "month" in c.lower() or "day" in c.lower() or c == "dt"]
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    cat_cols = [c for c in df.columns if c not in num_cols and c not in date_cols]

    if len(df) == 1 and num_cols:
        _kpi_row(df, num_cols)
        return

    if date_cols and num_cols:
        _line(df, date_cols[0], num_cols[:6], cat_cols, title)
    elif cat_cols and num_cols:
        _bar(df, cat_cols[0], num_cols[:4], title)
    elif len(num_cols) >= 2:
        fig = px.scatter(df, x=num_cols[0], y=num_cols[1], title=title)
        st.plotly_chart(fig, use_container_width=True, key=f"scatter_{_uid()}")
    else:
        st.dataframe(df, use_container_width=True)


def _kpi_row(df, num_cols):
    cols = st.columns(min(len(num_cols), 4))
    row = df.iloc[0]
    for i, c in enumerate(num_cols):
        with cols[i % len(cols)]:
            val = row[c]
            label = c.replace("_", " ").title()
            fmt = f"{val:.2f}%" if "pct" in c or "rate" in c else f"{val:,.0f}"
            st.metric(label, fmt)


def _line(df, x, y_cols, cat_cols, title):
    if cat_cols:
        for nc in y_cols[:2]:
            fig = px.line(df, x=x, y=nc, color=cat_cols[0],
                          title=f"{title} — {nc}", markers=True)
            fig.update_layout(hovermode="x unified", height=400)
            st.plotly_chart(fig, use_container_width=True, key=f"line_cat_{nc}_{_uid()}")
    else:
        fig = go.Figure()
        for i, nc in enumerate(y_cols):
            fig.add_trace(go.Scatter(
                x=df[x], y=df[nc], mode="lines+markers",
                name=nc.replace("_", " ").title(),
                line=dict(color=COLORS[i % len(COLORS)], width=2),
            ))
        fig.update_layout(title=title, hovermode="x unified", height=400,
                          legend=dict(orientation="h", y=-0.15))
        st.plotly_chart(fig, use_container_width=True, key=f"line_{_uid()}")


def _bar(df, cat, y_cols, title):
    fig = go.Figure()
    for i, nc in enumerate(y_cols):
        fig.add_trace(go.Bar(x=df[cat], y=df[nc],
                             name=nc.replace("_", " ").title(),
                             marker_color=COLORS[i % len(COLORS)]))
    fig.update_layout(title=title, barmode="group", hovermode="x unified", height=400)
    st.plotly_chart(fig, use_container_width=True, key=f"bar_{_uid()}")
