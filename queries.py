"""
All SQL queries for the Inbox Dashboard.
Validated against: BIGQUERY_SCHEMA_LEARNINGS_2, dim_conversations schema, OF1 answers.
Rules: partition filters, SAFE_DIVIDE, 2-day ETL lag, spam/ignored filters.
"""

# ── Tab 2: Monitoring — Hourly real-time (stg_messages) ──────────────────────

HOURLY_REALTIME = """
WITH ci AS (
  SELECT CURRENT_TIMESTAMP() AS now_ts,
    CURRENT_DATE() AS today,
    GREATEST(EXTRACT(HOUR FROM CURRENT_TIMESTAMP()) - 2, 0) AS safe_h
),
today_h AS (
  SELECT EXTRACT(HOUR FROM a.created_at) AS h,
    COUNT(*) AS msgs,
    COUNT(DISTINCT a.conversation_aggregate_id) AS convs,
    COUNT(DISTINCT a.conversation_message_sender_id) AS senders,
    COUNT(DISTINCT CASE WHEN a.conversation_message_number = 1
      THEN a.conversation_aggregate_id END) AS new_convs
  FROM `fiverr-dwh-data-prod.staging_table_events.stg_messages` a
  CROSS JOIN ci
  WHERE a._PARTITIONDATE = ci.today
    AND a.conversation_aggregate_type = 'inbox'
    AND EXTRACT(HOUR FROM a.created_at) < ci.safe_h
  GROUP BY 1
),
base_daily AS (
  SELECT a._PARTITIONDATE AS d,
    EXTRACT(HOUR FROM a.created_at) AS h,
    COUNT(*) AS msgs,
    COUNT(DISTINCT a.conversation_aggregate_id) AS convs,
    COUNT(DISTINCT a.conversation_message_sender_id) AS senders,
    COUNT(DISTINCT CASE WHEN a.conversation_message_number = 1
      THEN a.conversation_aggregate_id END) AS new_convs
  FROM `fiverr-dwh-data-prod.staging_table_events.stg_messages` a
  CROSS JOIN ci
  WHERE a._PARTITIONDATE IN (
    DATE_SUB(ci.today, INTERVAL 7 DAY),
    DATE_SUB(ci.today, INTERVAL 14 DAY),
    DATE_SUB(ci.today, INTERVAL 21 DAY),
    DATE_SUB(ci.today, INTERVAL 28 DAY)
  )
    AND a.conversation_aggregate_type = 'inbox'
    AND EXTRACT(HOUR FROM a.created_at) < ci.safe_h
  GROUP BY 1, 2
),
base_h AS (
  SELECT h,
    AVG(msgs) AS msgs,
    AVG(convs) AS convs,
    AVG(senders) AS senders,
    AVG(new_convs) AS new_convs
  FROM base_daily
  GROUP BY 1
)
SELECT
  COALESCE(t.h, b.h) AS hour_of_day,
  FORMAT('%02d:00', COALESCE(t.h, b.h)) AS hour_label,
  COALESCE(t.msgs, 0) AS today_messages,
  COALESCE(CAST(b.msgs AS INT64), 0) AS baseline_messages,
  COALESCE(t.convs, 0) AS today_conversations,
  COALESCE(CAST(b.convs AS INT64), 0) AS baseline_conversations,
  COALESCE(t.senders, 0) AS today_senders,
  COALESCE(CAST(b.senders AS INT64), 0) AS baseline_senders,
  COALESCE(t.new_convs, 0) AS today_new_conversations,
  COALESCE(CAST(b.new_convs AS INT64), 0) AS baseline_new_conversations
FROM today_h t
FULL OUTER JOIN base_h b ON t.h = b.h
ORDER BY 1
"""

# ── Tab 2: Monitoring — Daily messages (dim_messages, EXCLUDES today) ────────

DAILY_MESSAGES = """
WITH dm AS (
  SELECT DATE(msg.conversation.message.created_at) AS dt,
    COUNT(*) AS total_messages,
    COUNT(DISTINCT msg.conversation.id) AS active_conversations,
    COUNTIF(msg.offer_id IS NOT NULL) AS offers_sent
  FROM `fiverr-dwh-data-prod.dwh.dim_messages` msg
  WHERE _PARTITIONDATE >= DATE_SUB(CURRENT_DATE(), INTERVAL 60 DAY)
    AND _PARTITIONDATE <= DATE_SUB(CURRENT_DATE(), INTERVAL 2 DAY)
    AND (msg.is_ignored = FALSE OR msg.is_ignored IS NULL)
    AND msg.conversation.message.created_at IS NOT NULL
  GROUP BY 1
)
SELECT dt AS date, FORMAT_DATE('%A', dt) AS weekday,
  total_messages, active_conversations, offers_sent,
  AVG(total_messages) OVER (
    PARTITION BY EXTRACT(DAYOFWEEK FROM dt) ORDER BY dt
    ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS baseline_messages,
  AVG(active_conversations) OVER (
    PARTITION BY EXTRACT(DAYOFWEEK FROM dt) ORDER BY dt
    ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS baseline_conversations,
  AVG(offers_sent) OVER (
    PARTITION BY EXTRACT(DAYOFWEEK FROM dt) ORDER BY dt
    ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS baseline_offers
FROM dm
WHERE dt >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)
ORDER BY dt
"""

# ── Tab 2: Monitoring — Conversation metrics (14-day attribution window) ──────

DAILY_CONVERSATIONS = """
SELECT _PARTITIONDATE AS date,
  COUNT(DISTINCT conversation_id) AS new_conversations,
  COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END) AS converted_conversations,
  COUNT(DISTINCT CASE WHEN custom_offer_order = 1 THEN order_id END) AS co_orders,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS response_rate_pct,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS conversion_rate_pct,
  ROUND(AVG(CASE WHEN responded_conversation = 1
    THEN seller_response_time_to_first_message END) / 60.0, 1) AS avg_response_time_min
FROM `fiverr-dwh-data-prod.dwh.dim_conversations`
WHERE _PARTITIONDATE >= DATE_SUB(CURRENT_DATE(), INTERVAL 44 DAY)
  AND _PARTITIONDATE <= DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)
  AND conversation_id LIKE 'inbox%'
  AND buyer_id IS NOT NULL AND seller_id IS NOT NULL
  AND (is_spammer_sender = 0 OR is_spammer_sender IS NULL)
GROUP BY 1
ORDER BY 1
"""


def build_daily_conversations(extra_where: str = "", date_from=None, date_to=None,
                              sp_cte: str = "", sp_join: str = "") -> str:
    d_from = f"'{date_from}'" if date_from else "DATE_SUB(CURRENT_DATE(), INTERVAL 44 DAY)"
    d_to = f"'{date_to}'" if date_to else "DATE_SUB(CURRENT_DATE(), INTERVAL 14 DAY)"
    if sp_join:
        return f"""{sp_cte}SELECT date, new_conversations, response_rate_pct,
  conversion_rate_pct, avg_response_time_min
FROM (
  SELECT c._PARTITIONDATE AS date,
    COUNT(DISTINCT c.conversation_id) AS new_conversations,
    ROUND(SAFE_DIVIDE(
      COUNT(DISTINCT CASE WHEN c.responded_conversation = 1 THEN c.conversation_id END),
      COUNT(DISTINCT c.conversation_id)) * 100, 2) AS response_rate_pct,
    ROUND(SAFE_DIVIDE(
      COUNT(DISTINCT CASE WHEN c.is_converted = 1 THEN c.conversation_id END),
      COUNT(DISTINCT c.conversation_id)) * 100, 2) AS conversion_rate_pct,
    ROUND(AVG(CASE WHEN c.responded_conversation = 1
      THEN c.seller_response_time_to_first_message END) / 60.0, 1) AS avg_response_time_min
  FROM `fiverr-dwh-data-prod.dwh.dim_conversations` c
  {sp_join}
  WHERE c._PARTITIONDATE >= {d_from}
    AND c._PARTITIONDATE <= {d_to}
    AND c.conversation_id LIKE 'inbox%'
    AND c.buyer_id IS NOT NULL AND c.seller_id IS NOT NULL
    AND (c.is_spammer_sender = 0 OR c.is_spammer_sender IS NULL)
    {extra_where}
  GROUP BY c._PARTITIONDATE
) sub
ORDER BY 1
"""
    return f"""SELECT _PARTITIONDATE AS date,
  COUNT(DISTINCT conversation_id) AS new_conversations,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS response_rate_pct,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS conversion_rate_pct,
  ROUND(AVG(CASE WHEN responded_conversation = 1
    THEN seller_response_time_to_first_message END) / 60.0, 1) AS avg_response_time_min
FROM `fiverr-dwh-data-prod.dwh.dim_conversations`
WHERE _PARTITIONDATE >= {d_from}
  AND _PARTITIONDATE <= {d_to}
  AND conversation_id LIKE 'inbox%'
  AND buyer_id IS NOT NULL AND seller_id IS NOT NULL
  AND (is_spammer_sender = 0 OR is_spammer_sender IS NULL)
  {extra_where}
GROUP BY _PARTITIONDATE
ORDER BY 1
"""


def build_inbox_kpis(extra_where: str = "", date_from=None, date_to=None,
                     sp_cte: str = "", sp_join: str = "") -> str:
    d_from = f"'{date_from}'" if date_from else "DATE_SUB(CURRENT_DATE(), INTERVAL 74 DAY)"
    d_to = f"'{date_to}'" if date_to else "DATE_SUB(CURRENT_DATE(), INTERVAL 2 DAY)"
    if sp_join:
        return _build_inbox_kpis_with_join(sp_cte, sp_join, d_from, d_to, extra_where)
    return f"""SELECT _PARTITIONDATE AS date,
  COUNT(DISTINCT conversation_id) AS total_new_conversations,
  COUNT(DISTINCT buyer_id) AS unique_buyers,
  COUNT(DISTINCT seller_id) AS unique_sellers,
  COUNT(DISTINCT CASE WHEN buyer_type = 'ftb_buyer' THEN conversation_id END) AS ftb_conversations,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN buyer_type = 'ftb_buyer' THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS ftb_rate_pct,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS response_rate_pct,
  ROUND(AVG(CASE WHEN responded_conversation = 1
    THEN seller_response_time_to_first_message END) / 60.0, 1) AS avg_seller_response_time_min,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS conversion_rate_pct,
  ROUND(AVG(minutes_to_convert), 1) AS avg_minutes_to_convert,
  COUNT(DISTINCT CASE WHEN custom_offer_order = 1 THEN order_id END) AS co_orders_from_conversations,
  ROUND(AVG(messages_per_conversation), 1) AS avg_messages_per_conversation
FROM `fiverr-dwh-data-prod.dwh.dim_conversations`
WHERE _PARTITIONDATE >= {d_from}
  AND _PARTITIONDATE <= {d_to}
  AND conversation_id LIKE 'inbox%'
  AND buyer_id IS NOT NULL AND seller_id IS NOT NULL
  AND (is_spammer_sender = 0 OR is_spammer_sender IS NULL)
  {extra_where}
GROUP BY _PARTITIONDATE
ORDER BY 1
"""


def _build_inbox_kpis_with_join(sp_cte, sp_join, d_from, d_to, extra_where):
    return f"""{sp_cte}SELECT date,
  total_new_conversations, unique_buyers, unique_sellers,
  ftb_conversations, ftb_rate_pct, response_rate_pct,
  avg_seller_response_time_min, conversion_rate_pct,
  avg_minutes_to_convert, co_orders_from_conversations,
  avg_messages_per_conversation
FROM (
  SELECT c._PARTITIONDATE AS date,
    COUNT(DISTINCT c.conversation_id) AS total_new_conversations,
    COUNT(DISTINCT c.buyer_id) AS unique_buyers,
    COUNT(DISTINCT c.seller_id) AS unique_sellers,
    COUNT(DISTINCT CASE WHEN c.buyer_type = 'ftb_buyer' THEN c.conversation_id END) AS ftb_conversations,
    ROUND(SAFE_DIVIDE(
      COUNT(DISTINCT CASE WHEN c.buyer_type = 'ftb_buyer' THEN c.conversation_id END),
      COUNT(DISTINCT c.conversation_id)) * 100, 2) AS ftb_rate_pct,
    ROUND(SAFE_DIVIDE(
      COUNT(DISTINCT CASE WHEN c.responded_conversation = 1 THEN c.conversation_id END),
      COUNT(DISTINCT c.conversation_id)) * 100, 2) AS response_rate_pct,
    ROUND(AVG(CASE WHEN c.responded_conversation = 1
      THEN c.seller_response_time_to_first_message END) / 60.0, 1) AS avg_seller_response_time_min,
    ROUND(SAFE_DIVIDE(
      COUNT(DISTINCT CASE WHEN c.is_converted = 1 THEN c.conversation_id END),
      COUNT(DISTINCT c.conversation_id)) * 100, 2) AS conversion_rate_pct,
    ROUND(AVG(c.minutes_to_convert), 1) AS avg_minutes_to_convert,
    COUNT(DISTINCT CASE WHEN c.custom_offer_order = 1 THEN c.order_id END) AS co_orders_from_conversations,
    ROUND(AVG(c.messages_per_conversation), 1) AS avg_messages_per_conversation
  FROM `fiverr-dwh-data-prod.dwh.dim_conversations` c
  {sp_join}
  WHERE c._PARTITIONDATE >= {d_from}
    AND c._PARTITIONDATE <= {d_to}
    AND c.conversation_id LIKE 'inbox%'
    AND c.buyer_id IS NOT NULL AND c.seller_id IS NOT NULL
    AND (c.is_spammer_sender = 0 OR c.is_spammer_sender IS NULL)
    {extra_where}
  GROUP BY c._PARTITIONDATE
) sub
ORDER BY 1
"""

# ── Tab 2: Monitoring — Edit & Delete (ms_messages_changed) ──────────────────

EDIT_DELETE_DAILY = """
SELECT
  DATE(mc._PARTITIONTIME) AS date,
  COUNTIF(mc.is_edited) AS edited_messages,
  COUNTIF(mc.is_deleted) AS deleted_messages,
  COUNT(*) AS total_changed
FROM `fiverr-dwh-data-prod.dwh.ms_messages_changed` mc
WHERE DATE(mc._PARTITIONTIME) >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)
  AND DATE(mc._PARTITIONTIME) <= DATE_SUB(CURRENT_DATE(), INTERVAL 2 DAY)
GROUP BY 1
ORDER BY 1
"""

# ── Tab 3: Inbox KPIs — data up to yesterday, with settled/unsettled flag ─────

INBOX_KPIS_DAILY = """
SELECT _PARTITIONDATE AS date,
  COUNT(DISTINCT conversation_id) AS total_new_conversations,
  COUNT(DISTINCT buyer_id) AS unique_buyers,
  COUNT(DISTINCT seller_id) AS unique_sellers,
  COUNT(DISTINCT CASE WHEN buyer_type = 'ftb_buyer' THEN conversation_id END) AS ftb_conversations,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN buyer_type = 'ftb_buyer' THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS ftb_rate_pct,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN responded_conversation = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS response_rate_pct,
  ROUND(AVG(CASE WHEN responded_conversation = 1
    THEN seller_response_time_to_first_message END) / 60.0, 1) AS avg_seller_response_time_min,
  ROUND(SAFE_DIVIDE(
    COUNT(DISTINCT CASE WHEN is_converted = 1 THEN conversation_id END),
    COUNT(DISTINCT conversation_id)) * 100, 2) AS conversion_rate_pct,
  ROUND(AVG(minutes_to_convert), 1) AS avg_minutes_to_convert,
  COUNT(DISTINCT CASE WHEN custom_offer_order = 1 THEN order_id END) AS co_orders_from_conversations,
  ROUND(AVG(messages_per_conversation), 1) AS avg_messages_per_conversation
FROM `fiverr-dwh-data-prod.dwh.dim_conversations`
WHERE _PARTITIONDATE >= DATE_SUB(CURRENT_DATE(), INTERVAL 74 DAY)
  AND _PARTITIONDATE <= DATE_SUB(CURRENT_DATE(), INTERVAL 2 DAY)
  AND conversation_id LIKE 'inbox%'
  AND buyer_id IS NOT NULL AND seller_id IS NOT NULL
  AND (is_spammer_sender = 0 OR is_spammer_sender IS NULL)
GROUP BY _PARTITIONDATE
ORDER BY 1
"""
