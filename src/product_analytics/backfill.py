"""Correct history in the open: keep what was published, apply a correction, and show what moved.

Published numbers are never overwritten. Each publish adds a version, so "what did we say in April?"
always has an answer.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from .metrics import metric_sql, read_metrics

LEDGER = """
CREATE SCHEMA IF NOT EXISTS published;
CREATE TABLE IF NOT EXISTS published.metric_values (
  version VARCHAR, data_through DATE, metric VARCHAR, platform VARCHAR, week DATE, value DOUBLE);
"""


def publish(con: duckdb.DuckDBPyConnection, root: Path, version: str) -> int:
    """Record every weekly metric as it stands now. A version can be written only once."""
    con.execute(LEDGER)
    if con.execute("SELECT 1 FROM published.metric_values WHERE version = ?", [version]).fetchone():
        raise ValueError(f"version '{version}' is already published and can't be changed")
    layer = read_metrics(root / "metrics" / "metrics.yml")
    # Only weeks that are over, and for slow metrics only weeks whose number is final.
    through = con.execute("SELECT max(received_date) FROM raw.load_log").fetchone()[0]
    con.execute("BEGIN")
    for name, m in layer["metrics"].items():
        days = 6 + 7 * m.get("lag_weeks", 0)
        for by in (None, "platform"):
            who = "platform" if by else "'all'"
            con.execute(
                f"""INSERT INTO published.metric_values
                SELECT '{version}', DATE '{through}', '{name}', {who}, period, value
                FROM ({metric_sql(layer, name, by)}) WHERE period + {days} <= DATE '{through}'"""
            )
    con.execute("COMMIT")
    return con.execute(
        "SELECT count(*) FROM published.metric_values WHERE version = ?", [version]
    ).fetchone()[0]


def compare(con: duckdb.DuckDBPyConnection, before: str, after: str) -> list[dict]:
    """Every published number in both versions, side by side."""
    rows = con.execute(
        """SELECT metric, platform, week::VARCHAR AS week, b.value AS before, a.value AS after
        FROM (SELECT * FROM published.metric_values WHERE version = ?) AS b
        FULL JOIN (SELECT * FROM published.metric_values WHERE version = ?) AS a
          USING (metric, platform, week) ORDER BY ALL""",
        [before, after],
    )
    cols = [c[0] for c in rows.description]
    return [dict(zip(cols, r, strict=True)) for r in rows.fetchall()]


def moved(row: dict) -> bool:
    if row["before"] is None or row["after"] is None:
        return True
    return abs(row["after"] - row["before"]) > 1e-9


def out_of_bounds(rows: list[dict], correction: dict) -> list[dict]:
    """Numbers that moved although the correction said they wouldn't."""
    may = correction["may_change"]
    platforms = {*may["platforms"], "all"}
    first_week = {metric: str(week) for metric, week in may["metrics"].items()}
    return [
        r
        for r in rows
        if moved(r)
        and not (r["platform"] in platforms and r["week"] >= first_week.get(r["metric"], "9999"))
    ]


def check(rows: list[dict], correction: dict) -> None:
    bad = out_of_bounds(rows, correction)
    if bad:
        first = "\n".join(
            f"  {r['metric']}, {r['platform']}, week of {r['week']}: {r['before']} -> {r['after']}"
            for r in bad[:10]
        )
        raise ValueError(
            f"{correction['name']} moved {len(bad)} numbers it said it wouldn't:\n{first}\n"
            "Either the correction repairs too much, or 'may_change' is incomplete."
        )


def _plain(may: dict) -> dict:
    return may | {"metrics": {k: str(v) for k, v in may["metrics"].items()}}


def report(con: duckdb.DuckDBPyConnection, correction: dict, root: Path) -> dict:
    """Everything the page and the notice need."""
    name = correction["name"]
    layer = read_metrics(root / "metrics" / "metrics.yml")["metrics"]
    released = con.execute(
        "SELECT events_released FROM raw.correction_log WHERE name = ?", [name]
    ).fetchone()[0]
    later, people = con.execute(
        """SELECT count(*) FILTER (e.batch_id > c.batch_id),
          count(DISTINCT user_id) FILTER (e.batch_id = c.batch_id)
        FROM raw.events AS e JOIN raw.correction_log AS c ON c.name = e.corrected_by
        WHERE c.name = ?""",
        [name],
    ).fetchone()
    return {
        "correction": correction | {"may_change": _plain(correction["may_change"])},
        "released": released,
        "people": people,
        "accepted_later": later,
        "metrics": {k: v["description"] for k, v in layer.items()},
        "values": compare(con, f"{name}: before", f"{name}: after"),
    }


def notice(r: dict) -> str:
    """The message to send to everyone who used the numbers."""
    c = r["correction"]
    rows = [v for v in r["values"] if moved(v)]
    share = {k for k, d in r["metrics"].items() if d.startswith("Share of")}

    def show(metric: str, value: float) -> str:
        return f"{value:.1%}" if metric in share else f"{value:,.0f}"

    table = "\n".join(
        f"| {v['metric']} | {v['platform']} | {v['week']} | {show(v['metric'], v['before'])} "
        f"| {show(v['metric'], v['after'])} |"
        for v in rows
        if v["platform"] in c["may_change"]["platforms"]
    )
    names = ", ".join(c["may_change"]["metrics"])
    all_platforms = {v["platform"] for v in r["values"]} - {"all"}
    others = ", ".join(sorted(all_platforms - set(c["may_change"]["platforms"]))).capitalize()
    same = ", ".join(m for m in r["metrics"] if m not in c["may_change"]["metrics"])
    return f"""# Correction: {c["title"]}

*Found {c["found_on"]}. Owner: {c["owner"]}. Written by `pa export`. The product is fictional and the data is simulated.*

**{c["headline"].strip()}**

**What went wrong.** {c["problem"].strip()}

**What we fixed.** {c["repair"].strip()} That released {r["released"]:,} events from {r["people"]:,} people.

**What we can't fix.** {c["not_repaired"].strip()}

## What moved

{len(rows)} of {len(r["values"])} published weekly numbers: {names}. Totals moved too. By platform:

| Metric | Platform | Week of | We said | Correct |
|---|---|---|---|---|
{table}

## What didn't

{others}, every week before the ones above, and these metrics: {same}.

## What to do

If you made a call from any of the numbers above, look at it again. The old numbers are kept, so you can still see
what you saw then: `published.metric_values`, version `{c["name"]}: before`.
"""
