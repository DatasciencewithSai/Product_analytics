"""The pipeline must recover what really happened in the simulated world."""

import duckdb
import pandas as pd
import pytest
from conftest import PLAN

from product_analytics.cli import build
from product_analytics.load import load


def one(con, sql):
    return con.execute(sql).fetchone()[0]


def test_clean_events_equal_what_was_delivered(con, truth):
    """Repeats from retries and the Android bug are gone, and nothing real is lost."""
    sql = "SELECT event_name, count(*) FROM intermediate.int_events_deduped GROUP BY 1"
    got = dict(con.execute(sql).fetchall())
    want = truth["events_delivered"]  # includes the ones a correction released
    assert got == want


def test_raw_events_would_have_been_wrong(con, truth):
    raw = one(con, "SELECT count(*) FROM raw.events WHERE event_name = 'invite_sent'")
    assert raw >= truth["events_delivered"]["invite_sent"] + truth["bug_extra_fires"]
    assert truth["bug_extra_fires"] > 50


def test_broken_events_are_quarantined_then_released(con, truth):
    rows = con.execute(
        "SELECT reason, count(*), count(released_in) FROM raw.events_quarantine GROUP BY 1"
    ).fetchall()
    accepted = one(con, "SELECT count(*) FROM raw.events WHERE corrected_by IS NOT NULL")
    ((reason, quarantined, released),) = rows
    assert reason == "items_added: missing item_count"
    assert released == quarantined > 100
    assert accepted == truth["missing_property_rows"] > released  # later ones never waited


def test_backend_counts_are_complete(con, truth):
    assert one(con, "SELECT count(*) FROM marts.dim_users") == truth["accounts"] - 12  # employees
    assert one(con, "SELECT count(*) FROM marts.fct_shares") == truth["shares"]
    assert one(con, "SELECT count(accepted_at) FROM marts.fct_shares") == truth["accepted"]


def test_wrong_device_clocks_are_corrected(con):
    """Events can't happen before the first day or after the last one."""
    lo, hi = con.execute("SELECT min(event_date), max(event_date) FROM marts.fct_events").fetchone()
    assert (str(lo), str(hi)) == ("2026-01-05", "2026-07-05")
    far_off = "count(*) FILTER (abs(date_diff('hour', client_ts, sent_ts)) < 1 AND "
    far_off += "abs(date_diff('hour', sent_ts, received_ts)) > 24)"
    assert one(con, f"SELECT {far_off} FROM raw.events") > 0


def test_blocked_web_users_are_flagged_not_counted_as_inactive(con):
    sql = "SELECT signup_platform, avg(is_tracked::INT) FROM marts.dim_users GROUP BY 1"
    tracked = dict(con.execute(sql).fetchall())
    assert tracked["ios"] == tracked["android"] == 1
    assert tracked["web"] == pytest.approx(0.82, abs=0.04)


def test_daily_loads_give_the_same_result_as_one_big_load(raw, db, tmp_path):
    path = tmp_path / "steps.duckdb"
    # Three cuts are a day apart, inside the Android bug, so late events and signups cross them.
    for day in (
        "2026-04-10",
        "2026-04-26",
        "2026-04-28",
        "2026-05-05",
        "2026-05-06",
        "2026-05-07",
        None,
    ):
        load(path, raw, PLAN, through=day)
        build(path)
    assert load(path, raw, PLAN) == 0  # nothing new, nothing loaded twice
    with duckdb.connect() as con:
        con.execute(f"ATTACH '{path}' AS steps (READ_ONLY); ATTACH '{db}' AS big (READ_ONLY)")
        tables = """SELECT table_schema || '.' || table_name FROM information_schema.tables
            WHERE table_catalog = 'big' AND table_schema IN ('marts', 'reports')"""
        tables = [r[0] for r in con.execute(tables).fetchall()]
        assert len(tables) >= 11
        for table in tables:
            a, b = f"SELECT * FROM steps.{table}", f"SELECT * FROM big.{table}"
            extra = f"SELECT count(*) FROM (({a} EXCEPT ALL {b}) UNION ALL ({b} EXCEPT ALL {a}))"
            assert one(con, extra) == 0, table
        # The case that makes this hard did happen: a late event landed in a session already built.
        reopened = """SELECT count(*) FROM (SELECT session_id FROM steps.marts.fct_events
            GROUP BY session_id HAVING max(received_date) > '2026-05-06'
              AND min(received_date) <= '2026-05-06')"""
        assert one(con, reopened) > 0


def test_a_day_that_arrives_out_of_order_is_refused(raw, tmp_path):
    path = tmp_path / "w.duckdb"
    load(path, raw, PLAN, through="2026-01-08")
    with duckdb.connect(str(path)) as con:
        con.execute("DELETE FROM raw.load_log WHERE received_date = '2026-01-06'")
    with pytest.raises(ValueError, match="2026-01-06 arrived after"):
        load(path, raw, PLAN, through="2026-01-08")


def test_simulation_is_repeatable(raw, tmp_path):
    from product_analytics.simulate import World, simulate

    simulate(tmp_path, World(seed=11, scale=1.0))
    name = "events/2026-05-05.parquet"
    pd.testing.assert_frame_equal(pd.read_parquet(tmp_path / name), pd.read_parquet(raw / name))
