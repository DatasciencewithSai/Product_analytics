"""Write everything people read: dashboard/data.js, xray/data.js, the docs and the README results table.

All of it comes from the warehouse, so no number is typed by hand.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb

from .analysis import records, run_all
from .backfill import notice, report
from .load import read_corrections, read_plan
from .metrics import metric_sql, read_metrics
from .xray import xray

START, END = "<!-- results:start -->", "<!-- results:end -->"


def collect(con: duckdb.DuckDBPyConnection, root: Path) -> dict:
    layer = read_metrics(root / "metrics" / "metrics.yml")
    last_week = con.execute("SELECT max(week) FROM reports.rpt_weekly_growth").fetchone()[0]
    metrics = {}
    for name, m in layer["metrics"].items():
        final = f"DATE '{last_week}' - {7 * m.get('lag_weeks', 0)}"
        series = {}
        for by in (None, "platform"):
            sql = f"SELECT * FROM ({metric_sql(layer, name, by)}) WHERE period <= {final}"
            for r in records(con, sql):
                series.setdefault(r.get("platform", "all"), []).append([r["period"], r["value"]])
        metrics[name] = {k: m[k] for k in ("owner", "description")} | {"series": series}
    plan = read_plan(root / "tracking" / "plan.yml")
    return {
        "metrics": metrics,
        "growth": records(
            con, "SELECT * FROM reports.rpt_weekly_growth ORDER BY week, signup_platform"
        ),
        "telemetry": records(
            con, "SELECT * FROM reports.rpt_telemetry_health ORDER BY week, platform"
        ),
        "quarantine": records(
            con,
            """SELECT reason, platform, app_version, count(*) AS events, count(released_in) AS released
            FROM raw.events_quarantine GROUP BY ALL ORDER BY events DESC""",
        ),
        "retention_cohorts": records(
            con,
            """SELECT date_trunc('month', cohort_week)::DATE AS cohort, week_number,
              sum(users)::INT AS users, sum(active_users) / sum(users) AS rate
            FROM reports.rpt_retention WHERE cohort_week >= '2026-01-05'
            GROUP BY ALL HAVING count(DISTINCT cohort_week) >= 3 ORDER BY ALL""",
        ),
        "retention_channels": records(
            con,
            """SELECT channel, week_number, sum(active_users) / sum(users) AS rate
            FROM reports.rpt_retention GROUP BY ALL HAVING sum(users) >= 200 ORDER BY ALL""",
        ),
        "mrr": records(con, "SELECT * FROM reports.rpt_mrr ORDER BY month"),
        "journeys": records(
            con,
            "SELECT * FROM reports.rpt_journeys ORDER BY step, sessions DESC, from_step, to_step",
        ),
        "analysis": run_all(con),
        "sizing": json.loads((root / "sims" / "sizing.json").read_text()),
        "scale": scale_rows(json.loads((root / "sims" / "scale.json").read_text())),
        "events": [
            {"event": k, "owner": v["owner"], "question": v["question"]}
            for k, v in plan["events"].items()
        ],
    }


def scale_rows(result: dict) -> list[dict]:
    """One row per size: seconds to build everything, and to add one day, before and after."""
    rows = []
    for _, s in sorted(result["sizes"].items(), key=lambda kv: int(kv[0])):
        row = {"events": s["events"], "new_events": s["new_events"], "machine": result["machine"]}
        for when in ("before", "after"):
            row[f"{when}_full"] = s[when]["full"]["seconds"]
            row[f"{when}_day"] = s[when]["one_day"]["seconds"]
        rows.append(row)
    return rows


def _round(x):
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_round(v) for v in x]
    if hasattr(x, "item"):
        x = x.item()
    if hasattr(x, "as_integer_ratio") and not isinstance(x, (int, bool)):
        return round(float(x), 5)
    return x


def pct(x: float, signed: bool = False) -> str:
    return f"{x:+.0%}" if signed else f"{x:.0%}"


def results_table(d: dict) -> str:
    a, z = d["analysis"], d["sizing"]
    f, act, fc, s = a["false_alarm"], a["activation"], a["forecast"], a["sharers"]
    rows = [
        (
            "Did invites jump in the week of 4 May?",
            f"No. Raw events say {pct(f['raw_change'], True)}; the backend says "
            f"{pct(f['backend_change'], True)}. An Android release sent each invite event three times",
        ),
        (
            "Can we see everyone?",
            f"No. Ad blockers hide {pct(1 - f['web_coverage'])} of web invites, so invite volumes "
            "come from the backend",
        ),
        (
            "Why did activation fall in late May?",
            f"It fell from {pct(act['before'])} to {pct(act['after'])}. "
            f"{pct(act['mix'] / (act['after'] - act['before']))} of that is who signed up (a paid campaign), "
            "not the product",
        ),
        (
            "Where does the feature leak?",
            f"Invited people finish signup {pct(a['funnel']['finish_rate'])} of the time; "
            f"others finish the same form {pct(a['funnel']['usual_finish_rate'])} of the time",
        ),
        (
            "Do shared lists keep people?",
            f"Not proven. The gap is {s['naive_gap'] * 100:.1f} points, or {s['adjusted_gap'] * 100:.1f} "
            f"(± {1.96 * s['adjusted_se'] * 100:.1f}) among equally active people",
        ),
        (
            "Can active users be forecast?",
            f"Yes. Off by {fc['error_cohort']:.1%} on four unseen weeks, against "
            f'{fc["error_same"]:.1%} for "same as last week"',
        ),
        (
            "What should we do next?",
            f"Fix invite signup. Sized at {pct(a['options']['fix_lift'], True)} joins a week; "
            f"rerunning the simulated world with the fix gave {pct(z['fix_lift'], True)}",
        ),
    ]
    return "\n".join(["| Question | Answer |", "|---|---|", *(f"| {q} | {t} |" for q, t in rows)])


def decision_memo(d: dict) -> str:
    a, z = d["analysis"], d["sizing"]
    f, o, act = a["funnel"], a["options"], a["activation"]
    s, alarm = a["sharers"], a["false_alarm"]
    social = next(c for c in act["channels"] if c["channel"] == "paid_social")
    return f"""# Decision: what to do next with shared lists

*Written by `pa export` from the warehouse. The product is fictional and the data is simulated.*

**Recommendation: make it easier for invited people to finish signing up. Test it before launch.
Don't promote the Share button yet.**

## Why

- Since launch, people sent {f["sent"]:,} invites that we could track.
- Of new people who start signing up from an invite, only {pct(f["finish_rate"])} finish.
  People who arrive any other way finish the same form {pct(f["usual_finish_rate"])} of the time.
- Invited people who already have the app don't have this problem:
  {pct(f["accepted_existing"] / f["opened_existing"])} of those who open an invite accept it.

## The options

| Option | Assumption | New people joining a week (now {o["joins_per_week"]:.0f}) |
|---|---|---|
| Fix invite signup | Closes half the gap: {pct(f["finish_rate"])} to {pct(o["target_finish_rate"])} | +{o["fix_joins"]:.0f} |
| Promote the Share button | 30% more invites, of the same quality | +{o["promote_joins"]:.0f} |

The fix wins if it lifts the finish rate past {pct(o["break_even_finish_rate"])}. Below that, promoting Share is better.
Both effects multiply, so fixing signup first makes later promotion worth more.

## What would change this

- **The fix may not work.** The gap could come from who gets invited, not from the form. Only a test can tell.
- **Test plan:** randomize invites and measure the finish rate. Finding a 5-point rise needs {o["test_per_arm"]:,}
  people an arm, or about {math.ceil(o["test_weeks"])} weeks at {o["started_per_week"]:.0f} signup starts a week.
- **Stop if** 7-day activation of invited people drops. It is {pct(o["invite_activation"])} now.

## What we are not claiming

- **That shared lists improve retention.** Among equally active people the gap is
  {s["adjusted_gap"] * 100:.1f} points (± {1.96 * s["adjusted_se"] * 100:.1f}), and people who share may differ in other ways.
- **That invites jumped in May.** Raw events rose {pct(alarm["raw_change"])} in the week of 4 May. The backend rose
  {pct(alarm["backend_change"])}. An Android release fired the event three times.
- **That the product got worse in late May.** Activation fell from {pct(act["before"])} to {pct(act["after"])} because a paid
  campaign brought people who activate {pct(social["r1"])} of the time. Other channels barely moved.

## Was the sizing right?

A real team can't check this. A simulated one can: `sims/sizing.py` reruns the world {len(z["seeds"])} times with
each option in place from launch.

| Option | Sized | Simulated |
|---|---|---|
| Fix invite signup | {pct(o["fix_lift"], True)} | {pct(z["fix_lift"], True)} (± {1.96 * z["fix_lift_se"] * 100:.0f} points) |
| Promote the Share button | +30% | {pct(z["promote_lift"], True)} (± {1.96 * z["promote_lift_se"] * 100:.0f} points) |

The order was right. Both came out higher than sized, because people who join also send invites, which the
sizing leaves out.
"""


def scale_report(d: dict) -> str:
    rows, big = d["scale"], d["scale"][-1]

    def t(seconds: float) -> str:
        return f"{seconds:.0f} s" if seconds < 100 else f"{seconds / 60:.1f} min"

    body = "\n".join(
        f"| {r['events'] / 1e6:.0f} million | {r['new_events']:,} | {t(r['before_day'])} "
        f"| **{t(r['after_day'])}** | {r['before_day'] / r['after_day']:.1f}x "
        f"| {t(r['before_full'])} | {t(r['after_full'])} |"
        for r in rows
    )
    return f"""# What happens when the data grows

*Timings come from `sims/scale.py`, on one machine with {big["machine"]}. This page is written by `pa export`.*

**The problem.** Only one model was incremental. Every daily run recalculated sessions, user days and journeys from
the first event ever collected, even when nothing new had arrived.

**The result.** With {big["events"] / 1e6:.0f} million events, adding one day went from {t(big["before_day"])} to {t(big["after_day"])}.

| Events in history | New events that day | One day, before | One day, after | Faster | Full build, before | Full build, after |
|---|---|---|---|---|---|---|
{body}

## Why "just process the new rows" is wrong

A new event can change rows that are already written:

- **A late event can join two sessions into one.** A phone that was offline sends an event from two days ago. It lands
  between two sessions, and they become one.
- **A signup names the past.** Someone browses, then signs up. Everything the device did before now belongs to a person.

So each run finds the devices with news, works out the earliest moment their rows can change, and rewrites them from
there. Everything else stays. The rule is in
[rebuild_windows.sql](../warehouse/macros/rebuild_windows.sql).

**How we know it's right.** A test loads the data in five steps, with cuts a day apart in the middle of the Android bug,
and compares every mart and report with one big build, row by row. It also checks that late events did reopen sessions,
so the test can't pass by missing the hard case.

## Two attempts failed first

At 10 million events the first version of this change looked finished. At 100 million, with 4 GB of memory, it crashed
where the old code got through:

- **Sessions kept their steps in a list.** DuckDB can't move lists to disk when memory runs out. Four plain columns fixed it.
- **User days looked for changes in one big join** over every event. Finding the changed days first, then joining, fixed it.

Neither showed up at a tenth of the size with the same memory. That is the case for testing at the size you expect to reach.

## What it costs

- **A full build got a little slower:** {t(big["before_full"])} before, {t(big["after_full"])} after at the largest size.
- **It still isn't free.** Finding the rows to rewrite, and testing that IDs are unique, both read whole columns. That
  part grows with history. On a warehouse, partitioning by day would cut it.
- **Some changes still need a full rebuild** (`dbt build --full-refresh`): a new session rule, or an existing account
  being marked as an employee.

## What this doesn't show

- The larger sizes are copies of one simulated world with new IDs. The mix of late events and signups is the same at
  each size, but one giant customer or a very busy device would behave differently.
- Each time is one run, not an average, and repeat runs moved by up to about 20%. The gaps above are much larger than that. The
  "before" times at the largest size come from an earlier run on the same machine with the same settings.
- One machine with DuckDB is not a cluster. This shows how the design scales, not what it would cost on Databricks.
"""


def export(db: Path, root: Path) -> None:
    with duckdb.connect(str(db), read_only=True) as con:
        d = _round(collect(con, root))
        x = _round(xray(con))
        fixes = [
            _round(report(con, c, root))
            for c in read_corrections(root / "tracking" / "corrections")
        ]
    (root / "dashboard" / "data.js").write_text(
        "window.DATA = " + json.dumps(d, separators=(",", ":")) + ";\n"
    )
    (root / "xray" / "data.js").write_text(
        "window.XRAY = " + json.dumps(x, separators=(",", ":")) + ";\n"
    )
    for fix in fixes:
        (root / "docs" / "corrections" / f"{fix['correction']['name']}.md").write_text(notice(fix))
    (root / "backfill" / "data.js").write_text(
        "window.FIXES = " + json.dumps(fixes, separators=(",", ":")) + ";\n"
    )
    (root / "docs" / "DECISION.md").write_text(decision_memo(d))
    (root / "docs" / "SCALE.md").write_text(scale_report(d))
    readme = root / "README.md"
    text = readme.read_text()
    head, rest = text.split(START)
    tail = rest.split(END)[1]
    readme.write_text(f"{head}{START}\n{results_table(d)}\n{END}{tail}")
