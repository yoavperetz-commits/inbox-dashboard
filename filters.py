"""Shared filter controls for Monitoring and KPIs tabs."""
import datetime
import streamlit as st

BUYER_TYPES = ["All", "ftb_buyer", "repeat_buyer", "RNC", "stb_buyer"]
PLATFORMS = ["All", "web", "app", "mobile_web"]

TOP_SELLER_COUNTRIES = ["Pakistan", "United States", "United Kingdom", "India", "Bangladesh"]
TOP_BUYER_COUNTRIES = ["United States", "Poland", "United Kingdom", "Germany", "France"]

SELLER_COUNTRY_OPTIONS = TOP_SELLER_COUNTRIES + ["Other"]
BUYER_COUNTRY_OPTIONS = TOP_BUYER_COUNTRIES + ["Other"]

SP_TIERS = ["Premium", "Standard", "Kickstart"]
SP_TIER_MAP = {
    "Premium": ("'seller_plus_premium'",),
    "Standard": ("'seller_plus_standard'",),
    "Kickstart": ("'seller_plus_basic'", "'kickstart_basic'"),
}


def render_filters(tab_key: str) -> dict:
    """Render filter bar and return selected values."""
    with st.expander("🔍 Filters", expanded=False):
        c1, c2, c3 = st.columns(3)

        with c1:
            buyer_type = st.multiselect(
                "Buyer Type",
                options=BUYER_TYPES[1:],
                default=[],
                key=f"{tab_key}_buyer_type",
                placeholder="All buyer types",
            )

        with c2:
            platform = st.multiselect(
                "Platform",
                options=PLATFORMS[1:],
                default=[],
                key=f"{tab_key}_platform",
                placeholder="All platforms",
            )

        with c3:
            today = datetime.date.today()
            date_range = st.date_input(
                "Date Range (overrides default window)",
                value=(),
                max_value=today - datetime.timedelta(days=2),
                key=f"{tab_key}_dates",
            )

        c4, c5, c6 = st.columns(3)
        with c4:
            seller_country = st.multiselect(
                "Seller Country (Top 5)",
                options=SELLER_COUNTRY_OPTIONS,
                default=[],
                key=f"{tab_key}_seller_country",
                placeholder="All seller countries",
            )

        with c5:
            buyer_country = st.multiselect(
                "Buyer Country (Top 5)",
                options=BUYER_COUNTRY_OPTIONS,
                default=[],
                key=f"{tab_key}_buyer_country",
                placeholder="All buyer countries",
            )

        with c6:
            sp_tier = st.multiselect(
                "Seller Plus Program",
                options=SP_TIERS,
                default=[],
                key=f"{tab_key}_sp_tier",
                placeholder="All sellers",
            )

    return {
        "buyer_type": buyer_type if buyer_type else None,
        "platform": platform if platform else None,
        "date_from": date_range[0] if isinstance(date_range, tuple) and len(date_range) == 2 else None,
        "date_to": date_range[1] if isinstance(date_range, tuple) and len(date_range) == 2 else None,
        "seller_country": seller_country if seller_country else None,
        "buyer_country": buyer_country if buyer_country else None,
        "sp_tier": sp_tier if sp_tier else None,
    }


def _country_clause(selected: list, top_list: list, field: str) -> str:
    """Build a WHERE clause for country filters with Other support."""
    named = [c for c in selected if c != "Other"]
    has_other = "Other" in selected

    if named and has_other:
        in_vals = ", ".join(f"'{c}'" for c in named)
        not_in_vals = ", ".join(f"'{c}'" for c in top_list)
        return f"AND ({field} IN ({in_vals}) OR {field} NOT IN ({not_in_vals}))"
    elif named:
        in_vals = ", ".join(f"'{c}'" for c in named)
        return f"AND {field} IN ({in_vals})"
    elif has_other:
        not_in_vals = ", ".join(f"'{c}'" for c in top_list)
        return f"AND {field} NOT IN ({not_in_vals})"
    return ""


def build_sp_sql(filters: dict) -> tuple:
    """Return (sp_cte, sp_join) SQL fragments. Empty strings if no SP filter."""
    tiers = filters.get("sp_tier")
    if not tiers:
        return "", ""
    type_vals = []
    for t in tiers:
        type_vals.extend(SP_TIER_MAP.get(t, ()))
    in_clause = ", ".join(type_vals)
    sp_cte = f"""WITH sp AS (
  SELECT DISTINCT user_id AS seller_id
  FROM `fiverr-dwh-data-prod.dwh.ms_seller_plus_enrollments_by_date`
  WHERE DATE(_PARTITIONTIME) = DATE_SUB(CURRENT_DATE(), INTERVAL 1 DAY)
    AND end_date_final IS NULL
    AND program.type IN ({in_clause})
  QUALIFY ROW_NUMBER() OVER (PARTITION BY program_enrollment_id, DATE(_partitiontime) ORDER BY start_date DESC) = 1
)
"""
    sp_join = "JOIN sp ON c.seller_id = sp.seller_id"
    return sp_cte, sp_join


def build_where_clauses(filters: dict) -> str:
    """Build additional WHERE clauses from filter dict."""
    clauses = []

    if filters.get("buyer_type"):
        vals = ", ".join(f"'{v}'" for v in filters["buyer_type"])
        clauses.append(f"AND buyer_type IN ({vals})")

    if filters.get("platform"):
        vals = ", ".join(f"'{v}'" for v in filters["platform"])
        clauses.append(f"AND platform_first_message IN ({vals})")

    if filters.get("seller_country"):
        clause = _country_clause(filters["seller_country"], TOP_SELLER_COUNTRIES, "seller_country")
        if clause:
            clauses.append(clause)

    if filters.get("buyer_country"):
        clause = _country_clause(filters["buyer_country"], TOP_BUYER_COUNTRIES, "buyer_country")
        if clause:
            clauses.append(clause)

    return "\n  ".join(clauses)


def filters_cache_key(filters: dict) -> str:
    """Generate a stable cache key suffix from active filters."""
    parts = []
    if filters.get("buyer_type"):
        parts.append("bt_" + "_".join(sorted(filters["buyer_type"])))
    if filters.get("platform"):
        parts.append("pl_" + "_".join(sorted(filters["platform"])))
    if filters.get("date_from"):
        parts.append(f"df_{filters['date_from']}")
    if filters.get("date_to"):
        parts.append(f"dt_{filters['date_to']}")
    if filters.get("seller_country"):
        parts.append("sc_" + "_".join(sorted(filters["seller_country"])))
    if filters.get("buyer_country"):
        parts.append("bc_" + "_".join(sorted(filters["buyer_country"])))
    if filters.get("sp_tier"):
        parts.append("sp_" + "_".join(sorted(filters["sp_tier"])))
    return "__".join(parts) if parts else "default"
