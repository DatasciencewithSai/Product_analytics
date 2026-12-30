"""Load raw files into DuckDB, one received day at a time, enforcing the tracking plan.

Loading a day twice gives the same result: the day is deleted and inserted in one transaction.
Events that break the plan go to raw.events_quarantine with a reason, never silently dropped.

Every load is a numbered batch. A correction is a batch too: it releases quarantined events, which
then reach the models like any other late arrival.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import yaml

SQL_TYPES = {"string": "VARCHAR", "integer": "BIGINT", "timestamp": "TIMESTAMP"}
SETUP = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.events (
  event_id VARCHAR, event_name VARCHAR, client_ts TIMESTAMP, sent_ts TIMESTAMP,
  received_ts TIMESTAMP, device_id VARCHAR, user_id VARCHAR, platform VARCHAR,
  app_version VARCHAR, properties VARCHAR, received_date DATE, dedupe_key VARCHAR,
  batch_id INTEGER, corrected_by VARCHAR);
CREATE TABLE IF NOT EXISTS raw.events_quarantine AS
  SELECT *, NULL::VARCHAR AS reason, NULL::INTEGER AS released_in FROM raw.events LIMIT 0;
CREATE TABLE IF NOT EXISTS raw.load_log (
  received_date DATE PRIMARY KEY, rows_read BIGINT, rows_loaded BIGINT, rows_quarantined BIGINT,
  batch_id INTEGER);
CREATE TABLE IF NOT EXISTS raw.correction_log (
  name VARCHAR PRIMARY KEY, found_on DATE, events_released BIGINT, batch_id INTEGER);
"""


def read_plan(path: Path) -> dict:
    plan = yaml.safe_load(path.read_text())
    for name, event in plan["events"].items():
        for needed in ("owner", "question", "needs_user"):
            if needed not in event:
                raise ValueError(f"{name}: every event needs '{needed}'")
        key = event.get("unique_per")
        if key and not event.get("properties", {}).get(key, {}).get("required"):
            raise ValueError(f"{name}: unique_per '{key}' must be a required property")
        for prop, rule in event.get("properties", {}).items():
            if rule["type"] not in SQL_TYPES:
                raise ValueError(f"{name}.{prop}: unknown type {rule['type']}")
    return plan


def violation_sql(plan: dict) -> str:
    """A CASE expression that gives the first broken rule, or NULL for a valid event."""
    when = []
    for col, rule in plan["envelope"].items():
        if rule["required"]:
            when.append((f"{col} IS NULL", f"missing {col}"))
        if "allowed" in rule:
            values = ", ".join(f"'{v}'" for v in rule["allowed"])
            when.append((f"{col} NOT IN ({values})", f"unknown {col}"))
    names = ", ".join(f"'{n}'" for n in plan["events"])
    when.append((f"event_name NOT IN ({names})", "event not in plan"))
    for name, event in plan["events"].items():
        this = f"event_name = '{name}'"
        if event["needs_user"]:
            when.append((f"{this} AND user_id IS NULL", f"{name}: missing user_id"))
        for prop, rule in event.get("properties", {}).items():
            value = f"json_extract_string(properties, '$.{prop}')"
            typed = f"TRY_CAST({value} AS {SQL_TYPES[rule['type']]})"
            if rule.get("required"):
                when.append((f"{this} AND {value} IS NULL", f"{name}: missing {prop}"))
            when.append(
                (f"{this} AND {value} IS NOT NULL AND {typed} IS NULL", f"{name}: bad type {prop}")
            )
            if "min" in rule:
                when.append((f"{this} AND {typed} < {rule['min']}", f"{name}: {prop} too small"))
    cases = "\n".join(f"WHEN {test} THEN '{reason}'" for test, reason in when)
    return f"CASE {cases} END"


def dedupe_key_sql(plan: dict) -> str:
    """Two events with the same key are the same thing happening once."""
    cases = " ".join(
        f"WHEN event_name = '{name}' THEN event_name || ':' || "
        f"json_extract_string(properties, '$.{event['unique_per']}')"
        for name, event in plan["events"].items()
        if "unique_per" in event
    )
    return f"CASE {cases} ELSE event_id END" if cases else "event_id"


def read_corrections(folder: Path) -> list[dict]:
    """Every correction, oldest first."""
    found = [yaml.safe_load(p.read_text()) for p in sorted(folder.glob("*.yml"))]
    for c in found:
        for needed in (
            "name",
            "title",
            "headline",
            "found_on",
            "owner",
            "problem",
            "repair",
            "match",
            "may_change",
        ):
            if needed not in c:
                raise ValueError(f"correction {c.get('name')}: needs '{needed}'")
        if "reason" not in c["match"]:
            raise ValueError(f"correction {c['name']}: 'match' needs the quarantine reason")
        c["found_on"] = str(c["found_on"])
    return sorted(found, key=lambda c: c["found_on"])


def match_sql(correction: dict) -> str:
    return " AND ".join(f"{col} = '{value}'" for col, value in correction["match"].items())


def _next_batch(con: duckdb.DuckDBPyConnection) -> int:
    return con.execute(
        """SELECT 1 + greatest(0, (SELECT max(batch_id) FROM raw.load_log),
                                  (SELECT max(batch_id) FROM raw.correction_log))"""
    ).fetchone()[0]


def release(con: duckdb.DuckDBPyConnection, correction: dict) -> int:
    """Move the events a correction repairs out of quarantine, as one batch. Safe to run twice."""
    name = correction["name"]
    if con.execute("SELECT 1 FROM raw.correction_log WHERE name = ?", [name]).fetchone():
        return 0
    batch = _next_batch(con)
    which = f"released_in IS NULL AND {match_sql(correction)}"
    con.execute("BEGIN")
    try:
        con.execute(
            f"""INSERT INTO raw.events BY NAME
            SELECT * EXCLUDE (reason, released_in)
              REPLACE ({batch} AS batch_id, '{name}' AS corrected_by)
            FROM raw.events_quarantine WHERE {which}"""
        )
        n = con.execute(f"SELECT count(*) FROM raw.events_quarantine WHERE {which}").fetchone()[0]
        con.execute(f"UPDATE raw.events_quarantine SET released_in = {batch} WHERE {which}")
        con.execute(
            "INSERT INTO raw.correction_log VALUES (?, ?, ?, ?)",
            [name, correction["found_on"], n, batch],
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return n


def load(db: Path, raw: Path, plan_path: Path, through: str | None = None) -> int:
    """Load every received day not loaded yet, in order. Returns how many days were loaded.

    A correction is applied just before the day it was found, so any path to a date ends the same.
    """
    plan = read_plan(plan_path)
    corrections = read_corrections(plan_path.parent / "corrections")
    db.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db)) as con:
        con.execute(SETUP)
        done = {str(r[0]) for r in con.execute("SELECT received_date FROM raw.load_log").fetchall()}
        days = sorted(p.stem for p in (raw / "events").glob("*.parquet"))
        days = [d for d in days if d not in done and (through is None or d <= through)]
        if done and days and min(days) < max(done):
            raise ValueError(
                f"{min(days)} arrived after {max(done)} was loaded. Start from an empty database."
            )
        for day in days:
            known = [c for c in corrections if c["found_on"] <= day]
            for c in known:
                release(con, c)
            _load_day(con, raw / "events" / f"{day}.parquet", day, plan, known)
        _load_backend(con, raw, through)
    return len(days)


def _load_day(
    con: duckdb.DuckDBPyConnection, file: Path, day: str, plan: dict, known: list[dict]
) -> None:
    batch = _next_batch(con)
    corrected = " ".join(f"WHEN {match_sql(c)} THEN '{c['name']}'" for c in known)
    corrected = f"CASE {corrected} END" if known else "NULL::VARCHAR"
    con.execute("BEGIN")
    try:
        con.execute(
            f"""CREATE OR REPLACE TEMP TABLE batch AS
            SELECT * REPLACE (CASE WHEN corrected_by IS NULL THEN reason END AS reason)
            FROM (SELECT *, {corrected} AS corrected_by FROM (
              SELECT *, DATE '{day}' AS received_date, {dedupe_key_sql(plan)} AS dedupe_key,
                     {batch} AS batch_id, {violation_sql(plan)} AS reason
              FROM read_parquet(?)))""",
            [str(file)],
        )
        for table in ("events", "events_quarantine", "load_log"):
            con.execute(f"DELETE FROM raw.{table} WHERE received_date = DATE '{day}'")
        con.execute(
            "INSERT INTO raw.events BY NAME SELECT * EXCLUDE reason FROM batch WHERE reason IS NULL"
        )
        con.execute(
            "INSERT INTO raw.events_quarantine BY NAME SELECT * FROM batch WHERE reason IS NOT NULL"
        )
        con.execute(
            f"""INSERT INTO raw.load_log
            SELECT DATE '{day}', count(*), count(*) FILTER (reason IS NULL), count(reason),
                   {batch}
            FROM batch"""
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def _load_backend(con: duckdb.DuckDBPyConnection, raw: Path, through: str | None) -> None:
    """Backend tables are full copies, as they stood at the end of the `through` day."""
    end = f"DATE '{through}' + 1" if through else "TIMESTAMP '9999-01-01'"
    for table, ts in (("accounts", "created_at"), ("subscription_changes", "changed_at")):
        con.execute(
            f"CREATE OR REPLACE TABLE raw.{table} AS "
            f"SELECT * FROM read_parquet('{raw / table}.parquet') WHERE {ts} < {end}"
        )
    con.execute(
        f"""CREATE OR REPLACE TABLE raw.list_shares AS
        SELECT * REPLACE (
          CASE WHEN accepted_at < {end} THEN accepted_at END AS accepted_at,
          CASE WHEN accepted_at < {end} THEN invitee_user_id END AS invitee_user_id)
        FROM read_parquet('{raw / "list_shares"}.parquet') WHERE created_at < {end}"""
    )
