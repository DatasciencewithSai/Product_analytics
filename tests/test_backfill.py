"""A correction repairs what it says, changes nothing else, and never rewrites published numbers."""

import copy

import duckdb
import pytest
from conftest import PLAN, ROOT

from product_analytics.backfill import check, compare, moved, notice, publish, report
from product_analytics.load import read_corrections, release

FIX = read_corrections(PLAN.parent / "corrections")[0]
BEFORE, AFTER = f"{FIX['name']}: before", f"{FIX['name']}: after"


@pytest.fixture
def fixed(corrected):
    with duckdb.connect(str(corrected)) as con:
        yield con


def value(rows, metric, week, version):
    (r,) = [r for r in rows if (r["metric"], r["platform"], r["week"]) == (metric, "ios", week)]
    return r[version]


def test_active_users_were_understated_only_after_launch(fixed):
    rows = compare(fixed, BEFORE, AFTER)
    said, now = (value(rows, "weekly_active_users", "2026-04-06", v) for v in ("before", "after"))
    assert now / said > 1.05
    said, now = (value(rows, "weekly_active_users", "2026-03-30", v) for v in ("before", "after"))
    assert now == said


def test_only_expected_numbers_move(fixed):
    rows = compare(fixed, BEFORE, AFTER)
    check(rows, FIX)
    assert 0 < sum(map(moved, rows)) < len(rows) / 5


def test_a_side_effect_nobody_declared_stops_the_run(fixed):
    """People who joined the week before launch are affected too. Forgetting them must be caught."""
    careless = copy.deepcopy(FIX)
    careless["may_change"]["metrics"]["activation_rate"] = "2026-04-06"
    with pytest.raises(ValueError, match="activation_rate, all, week of 2026-03-30"):
        check(compare(fixed, BEFORE, AFTER), careless)


def test_published_numbers_cannot_be_replaced(fixed):
    with pytest.raises(ValueError, match="already published"):
        publish(fixed, ROOT, BEFORE)


def test_applying_a_correction_twice_changes_nothing(fixed):
    before = fixed.execute("SELECT count(*) FROM raw.events").fetchone()
    assert release(fixed, FIX) == 0
    assert fixed.execute("SELECT count(*) FROM raw.events").fetchone() == before


def test_corrected_metrics_equal_a_world_without_the_bug(fixed, tmp_path):
    from product_analytics.cli import build
    from product_analytics.load import load
    from product_analytics.simulate import World, simulate

    simulate(tmp_path / "raw", World(seed=11, scale=1.0, ios_missing=0))
    clean = tmp_path / "clean.duckdb"
    load(clean, tmp_path / "raw", PLAN, through="2026-04-26")
    build(clean)
    with duckdb.connect(str(clean)) as con:
        publish(con, ROOT, "clean")
        sql = "SELECT metric, platform, week, value FROM published.metric_values WHERE version = ?"
        want = sorted(con.execute(sql, ["clean"]).fetchall())
    assert sorted(fixed.execute(sql, [AFTER]).fetchall()) == want


def test_the_notice_lists_every_ios_number_that_moved(fixed):
    r = report(fixed, FIX, ROOT)
    n = sum(moved(v) and v["platform"] == "ios" for v in r["values"])
    table = [line for line in notice(r).splitlines() if line.startswith("| ") and "2026-" in line]
    assert len(table) == n
