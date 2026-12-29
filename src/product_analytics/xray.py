"""Take one number apart: every event behind it, with each cleaning step on or off.

The page in xray/ only draws this. All counts come from the warehouse, one query per combination.
"""

from __future__ import annotations

from itertools import product

import duckdb

WEEK, BEFORE = "2026-05-04", "2026-04-27"
STEPS = ("retries", "repeats", "clock", "backend")

# Every delivery of invite_sent, numbered so that 1 is the one a rule keeps.
DELIVERIES = """
deliveries AS (
  SELECT s.event_id, s.share_id, s.platform, s.app_version, r.client_ts, s.event_ts, s.received_ts,
    row_number() OVER (PARTITION BY s.event_id ORDER BY s.received_ts) AS delivery,
    row_number() OVER (PARTITION BY s.dedupe_key ORDER BY s.received_ts, s.event_id) AS fire,
    first_value(s.event_id) OVER (
      PARTITION BY s.dedupe_key ORDER BY s.received_ts, s.event_id) AS kept
  FROM staging.stg_events AS s
  JOIN raw.events AS r ON r.event_id = s.event_id AND r.received_ts = s.received_ts
  WHERE s.event_name = 'invite_sent'
),
hidden AS (  -- invites the backend knows about but no event ever reported
  SELECT share_id, platform, sent_at FROM staging.stg_shares
  WHERE share_id NOT IN (SELECT share_id FROM deliveries)
)"""


def count_sql(retries: bool, repeats: bool, clock: bool, backend: bool) -> str:
    """Invites per week and platform with these cleaning steps switched on."""
    when = "event_ts" if clock else "client_ts"
    keep = ["true"] + ["delivery = 1"] * retries + ["fire = 1"] * repeats
    sql = f"SELECT {when} AS ts, platform FROM deliveries WHERE {' AND '.join(keep)}"
    if backend:
        sql += " UNION ALL SELECT sent_at, platform FROM hidden"
    return f"""WITH {DELIVERIES}
      SELECT date_trunc('week', ts)::DATE::VARCHAR AS week, platform, count(*) FROM ({sql})
      WHERE date_trunc('week', ts) IN ('{WEEK}', '{BEFORE}') GROUP BY ALL"""


def _by_week(rows: list[tuple]) -> dict:
    out = {WEEK: dict.fromkeys(("ios", "android", "web"), 0), BEFORE: 0}
    for week, platform, n in rows:
        if week == WEEK:
            out[WEEK][platform] = n
        else:
            out[BEFORE] += n
    total = sum(out[WEEK].values())
    return {**out[WEEK], "total": total, "before": out[BEFORE], "change": total / out[BEFORE] - 1}


def xray(con: duckdb.DuckDBPyConnection) -> dict:
    counts = {}
    for on in product((False, True), repeat=len(STEPS)):
        key = "".join(str(int(x)) for x in on)
        counts[key] = _by_week(con.execute(count_sql(*on)).fetchall())
    truth = con.execute(
        f"""SELECT date_trunc('week', sent_at)::DATE::VARCHAR, platform, count(*)
        FROM staging.stg_shares WHERE date_trunc('week', sent_at) IN ('{WEEK}', '{BEFORE}')
        GROUP BY ALL"""
    ).fetchall()
    dots = con.execute(
        f"""WITH {DELIVERIES}, dots AS (
          SELECT platform,
            CASE WHEN delivery > 1 THEN 'retry' WHEN fire > 1 THEN 'repeat' ELSE 'good' END AS kind,
            date_trunc('week', client_ts) = '{WEEK}' AS device_says_this_week,
            date_trunc('week', event_ts) = '{WEEK}' AS this_week,
            event_id, share_id, app_version, client_ts, event_ts, received_ts, kept
          FROM deliveries
          UNION ALL
          SELECT platform, 'hidden', true, true, NULL, share_id, NULL, NULL, sent_at, NULL, NULL
          FROM hidden WHERE date_trunc('week', sent_at) = '{WEEK}'
        )
        SELECT * REPLACE (
          strftime(client_ts, '%Y-%m-%d %H:%M:%S.%g') AS client_ts,
          strftime(event_ts, '%Y-%m-%d %H:%M:%S.%g') AS event_ts,
          strftime(received_ts, '%Y-%m-%d %H:%M:%S.%g') AS received_ts,
          device_says_this_week::INT AS device_says_this_week, this_week::INT AS this_week)
        FROM dots WHERE device_says_this_week OR this_week
        ORDER BY event_ts, event_id, received_ts"""
    )
    columns = [c[0] for c in dots.description]
    return {
        "week": WEEK,
        "before": BEFORE,
        "steps": list(STEPS),
        "counts": counts,
        "truth": _by_week(truth),
        "columns": columns,
        "dots": [list(r) for r in dots.fetchall()],
    }
