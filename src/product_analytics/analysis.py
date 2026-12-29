"""The analyses behind the dashboard and the decision memo.

Each function answers one question from the warehouse and returns plain numbers.
"""

from __future__ import annotations

import math

import duckdb
import pandas as pd

LAUNCH = "2026-04-06"
CAMPAIGN = ("2026-05-25", "2026-06-14")  # signups during the paid social campaign
BEFORE = ("2026-05-04", "2026-05-24")  # the three weeks before it


def false_alarm(con: duckdb.DuckDBPyConnection) -> dict:
    """Did invites really jump in the week of 4 May?"""
    df = con.execute(
        """SELECT week, sum(raw_events) AS raw, sum(clean_events) AS clean,
                  sum(backend_invites) AS backend
        FROM reports.rpt_telemetry_health
        WHERE week IN ('2026-04-27', '2026-05-04') GROUP BY week ORDER BY week"""
    ).df()
    change = df[["raw", "clean", "backend"]].iloc[1] / df[["raw", "clean", "backend"]].iloc[0] - 1
    web = con.execute(
        """SELECT sum(clean_events) / sum(backend_invites) FROM reports.rpt_telemetry_health
        WHERE platform = 'web'"""
    ).fetchone()[0]
    quarantined, events = con.execute(
        "SELECT sum(rows_quarantined), sum(rows_read) FROM raw.load_log"
    ).fetchone()
    return {
        **{f"{k}_change": float(v) for k, v in change.items()},
        "web_coverage": web,
        "events": int(events),
        "quarantined": int(quarantined),
    }


def why_activation_fell(con: duckdb.DuckDBPyConnection) -> dict:
    """Split the change into mix (who signed up) and rate (how each channel behaved).

    A channel with no signups before counts fully as mix: its rate didn't change, it arrived.
    """
    df = con.execute(
        f"""SELECT channel,
          count(*) FILTER (signup_date <= '{BEFORE[1]}') AS n0,
          count(*) FILTER (signup_date >= '{CAMPAIGN[0]}') AS n1,
          coalesce(avg(is_activated::INT) FILTER (signup_date <= '{BEFORE[1]}'), 0) AS r0,
          avg(is_activated::INT) FILTER (signup_date >= '{CAMPAIGN[0]}') AS r1
        FROM marts.dim_users
        WHERE is_tracked AND first_week_complete
          AND signup_date BETWEEN '{BEFORE[0]}' AND '{CAMPAIGN[1]}'
        GROUP BY channel ORDER BY n1 DESC"""
    ).df()
    w0, w1 = df.n0 / df.n0.sum(), df.n1 / df.n1.sum()
    before, after = (w0 * df.r0).sum(), (w1 * df.r1).sum()
    base = df.r0.where(df.n0 > 0, df.r1)
    df["mix"] = (w1 - w0) * (base - before)
    df["rate"] = w1 * (df.r1 - base)
    return {
        "before": before,
        "after": after,
        "mix": df.mix.sum(),
        "rate": df.rate.sum(),
        "channels": df.to_dict("records"),
    }


def invite_funnel(con: duckdb.DuckDBPyConnection) -> dict:
    """Where do invited people drop out, and how does that compare with other signups?"""
    step = con.execute(
        """SELECT count(*) AS sent,
          count(opened_at) AS opened,
          count(*) FILTER (NOT opener_had_account) AS opened_new,
          count(*) FILTER (signup_started_at IS NOT NULL) AS started,
          count(*) FILTER (signup_started_at IS NOT NULL AND accept_tracked_at IS NOT NULL) AS finished,
          count(*) FILTER (opener_had_account) AS opened_existing,
          count(*) FILTER (opener_had_account AND accept_tracked_at IS NOT NULL) AS accepted_existing,
          count(accepted_at) AS accepted
        FROM marts.fct_shares WHERE send_was_tracked"""
    ).df()
    out = {k: int(v) for k, v in step.iloc[0].items()}
    out["finish_rate"] = out["finished"] / out["started"]
    # The same signup form, for people who came without an invite.
    out["usual_finish_rate"] = con.execute(
        f"""SELECT count(DISTINCT device_id) FILTER (event_name = 'signup_completed')
                 / count(DISTINCT device_id) FILTER (event_name = 'signup_started')
        FROM marts.fct_events
        WHERE event_date >= '{LAUNCH}' AND device_id NOT IN (
            SELECT device_id FROM marts.fct_events WHERE event_name = 'invite_opened')"""
    ).fetchone()[0]
    return out


def sharers_and_retention(con: duckdb.DuckDBPyConnection) -> dict:
    """Do people on a shared list stay longer? Compare people who were equally active before launch.

    Descriptive only. It can't rule out that people who were going to stay anyway share more.
    """
    df = con.execute(
        f"""WITH prior AS (
          SELECT user_id, count(*) FILTER (is_active) AS days FROM marts.fct_user_days
          WHERE activity_date >= DATE '{LAUNCH}' - 28 AND activity_date < '{LAUNCH}' GROUP BY user_id
        ), people AS (
          SELECT p.user_id, least(p.days // 4, 4) AS bucket,
            coalesce(u.first_shared_list_at < DATE '{LAUNCH}' + 28, false) AS sharer,
            EXISTS (SELECT 1 FROM marts.fct_user_days AS d WHERE d.user_id = p.user_id AND d.is_active
              AND d.activity_date BETWEEN DATE '{LAUNCH}' + 56 AND DATE '{LAUNCH}' + 69) AS stayed
          FROM prior AS p JOIN marts.dim_users AS u USING (user_id)
          WHERE u.signup_date < DATE '{LAUNCH}' - 28
            -- Everyone here was still around at the end of the period in which sharing is counted.
            AND EXISTS (SELECT 1 FROM marts.fct_user_days AS d WHERE d.user_id = p.user_id
              AND d.is_active AND d.activity_date BETWEEN DATE '{LAUNCH}' + 28 AND DATE '{LAUNCH}' + 41)
        )
        SELECT bucket, sharer, count(*) AS n, avg(stayed::INT) AS stayed
        FROM people GROUP BY ALL ORDER BY ALL"""
    ).df()
    t = df.pivot(index="bucket", columns="sharer")
    share, rest = t["n"][True], t["n"][False]
    naive = (t["stayed"][True] * share).sum() / share.sum()
    naive -= (t["stayed"][False] * rest).sum() / rest.sum()
    adjusted = ((t["stayed"][True] - t["stayed"][False]) * share).sum() / share.sum()
    var = (t["stayed"] * (1 - t["stayed"]) / t["n"]).sum(axis=1) * (share / share.sum()) ** 2
    return {
        "sharers": int(share.sum()),
        "others": int(rest.sum()),
        "naive_gap": naive,
        "adjusted_gap": adjusted,
        "adjusted_se": math.sqrt(var.sum()),
    }


def forecast_active_users(
    con: duckdb.DuckDBPyConnection, hold_out: int = 4, ahead: int = 8
) -> dict:
    """Forecast weekly active users from signup cohorts, and test it on weeks it hasn't seen.

    Each week's active users are the sum, over every past signup week, of signups times the share
    still active at that age. The two simple rivals are "same as last week" and "same growth again".
    """
    df = con.execute(
        """SELECT u.channel = 'paid_social' AS paid,
          date_diff('week', DATE '2026-01-05', u.signup_date) AS cohort,
          date_diff('week', DATE '2026-01-05', d.activity_date) AS week,
          count(DISTINCT user_id) AS active
        FROM marts.dim_users AS u JOIN marts.fct_user_days AS d USING (user_id)
        WHERE d.is_active GROUP BY ALL"""
    ).df()
    size = con.execute(
        """SELECT channel = 'paid_social' AS paid,
          date_diff('week', DATE '2026-01-05', signup_date) AS cohort, count(*) AS n
        FROM marts.dim_users GROUP BY ALL"""
    ).df()
    actual = df.groupby("week").active.sum()
    last = int(actual.index.max())

    def predict(known: int, steps: int) -> list[float]:
        curves, sizes = {}, {}
        for paid in (False, True):
            s = size[(size.paid == paid) & (size.cohort <= known)].set_index("cohort").n
            seen = df[(df.paid == paid) & (df.week <= known)]
            seen = seen.assign(age=seen.week - seen.cohort)
            curve = []
            for age in range(known + 1):
                old_enough = s[s.index + age <= known]
                if old_enough.sum() < 100:
                    break
                curve.append(seen[seen.age == age].active.sum() / old_enough.sum())
            # Older than we have seen: keep losing people at the recent average pace.
            if len(curve) > 5:
                pace = min((curve[-1] / curve[-5]) ** 0.25, 1.0)
            else:
                pace = 0.95
            while len(curve) < known + steps + 1:
                curve.append(curve[-1] * pace if curve else 0.0)
            curves[paid], sizes[paid] = curve, s.to_dict()
        for w in range(known + 1, known + steps + 1):
            sizes[False][w] = sum(sizes[False][k] for k in range(known - 3, known + 1)) / 4
            # The campaign's end date was known in advance: its last week is week 22.
            sizes[True][w] = sizes[True].get(known, 0) if w <= 22 else 0
        return [
            sum(n * curves[p][w - c] for p in sizes for c, n in sizes[p].items() if c <= w)
            for w in range(known + 1, known + steps + 1)
        ]

    known = last - hold_out
    truth = [int(actual[w]) for w in range(known + 1, last + 1)]
    growth = actual[known] / actual[known - 1]

    def error(guess):
        return sum(abs(g / t - 1) for g, t in zip(guess, truth, strict=True)) / hold_out

    return {
        "actual": [int(v) for v in actual],
        "test_weeks": list(range(known + 1, last + 1)),
        "test_forecast": predict(known, hold_out),
        "error_cohort": error(predict(known, hold_out)),
        "error_same": error([actual[known]] * hold_out),
        "error_growth": error([actual[known] * growth**i for i in range(1, hold_out + 1)]),
        "forecast": predict(last, ahead),
    }


def size_options(con: duckdb.DuckDBPyConnection, funnel: dict) -> dict:
    """What would each option add? Uses the last four weeks as the starting point."""
    joins, activated = con.execute(
        """SELECT count(*) / 4, avg(is_activated::INT) FILTER (is_tracked AND first_week_complete)
        FROM marts.dim_users WHERE channel = 'invite'
          AND signup_date > (SELECT max(event_date) - 28 FROM marts.fct_events)"""
    ).fetchone()
    started = con.execute(
        """SELECT count(signup_started_at) / 4 FROM marts.fct_shares
        WHERE signup_started_at::DATE > (SELECT max(event_date) - 28 FROM marts.fct_events)"""
    ).fetchone()[0]
    now, usual = funnel["finish_rate"], funnel["usual_finish_rate"]
    target = now + (usual - now) / 2
    fix = target / now - 1
    test = now + 0.05
    per_arm = math.ceil(
        (1.959964 + 0.841621) ** 2 * (now * (1 - now) + test * (1 - test)) / 0.05**2
    )
    return {
        "joins_per_week": joins,
        "invite_activation": activated,
        "target_finish_rate": target,
        "fix_joins": joins * fix,
        "fix_lift": fix,
        "promote_joins": joins * 0.30,
        "break_even_finish_rate": now * 1.30,
        "test_per_arm": per_arm,
        "test_weeks": 2 * per_arm / started,
        "started_per_week": started,
    }


def run_all(con: duckdb.DuckDBPyConnection) -> dict:
    funnel = invite_funnel(con)
    return {
        "false_alarm": false_alarm(con),
        "activation": why_activation_fell(con),
        "funnel": funnel,
        "sharers": sharers_and_retention(con),
        "forecast": forecast_active_users(con),
        "options": size_options(con, funnel),
    }


def records(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    df = con.execute(sql).df()
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].dt.strftime("%Y-%m-%d")
    return df.astype(object).where(df.notna(), None).to_dict("records")
