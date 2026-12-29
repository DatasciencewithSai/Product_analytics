import duckdb
import pytest
from conftest import PLAN, ROOT

from product_analytics.load import dedupe_key_sql, read_plan, violation_sql
from product_analytics.metrics import metric_sql, read_metrics

LAYER = read_metrics(ROOT / "metrics" / "metrics.yml")
GOOD = {
    "event_id": "e1",
    "event_name": "items_added",
    "client_ts": "2026-01-05 10:00:00",
    "sent_ts": "2026-01-05 10:00:01",
    "received_ts": "2026-01-05 10:00:02",
    "device_id": "d1",
    "user_id": "u1",
    "platform": "ios",
    "app_version": "5.0.0",
    "properties": '{"item_count": 3}',
}


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({}, None),
        ({"device_id": None}, "missing device_id"),
        ({"platform": "fridge"}, "unknown platform"),
        ({"event_name": "surprise"}, "event not in plan"),
        ({"user_id": None}, "items_added: missing user_id"),
        ({"properties": "{}"}, "items_added: missing item_count"),
        ({"properties": '{"item_count": "a few"}'}, "items_added: bad type item_count"),
        ({"properties": '{"item_count": 0}'}, "items_added: item_count too small"),
        ({"event_name": "app_opened", "user_id": None, "properties": "{}"}, None),
    ],
)
def test_each_broken_rule_gets_its_reason(change, reason):
    row = GOOD | change
    cols = ", ".join(f"?::VARCHAR AS {k}" for k in row)
    sql = f"SELECT {violation_sql(read_plan(PLAN))} FROM (SELECT {cols})"
    assert duckdb.execute(sql, list(row.values())).fetchone()[0] == reason


def test_invites_are_keyed_by_share_and_other_events_by_id():
    sql = f"""SELECT {dedupe_key_sql(read_plan(PLAN))} FROM (VALUES
        ('e1', 'invite_sent', '{{"share_id": "s1"}}'),
        ('e2', 'invite_sent', '{{"share_id": "s1"}}'),
        ('e3', 'app_opened', '{{}}')) AS t(event_id, event_name, properties)"""
    assert duckdb.execute(sql).fetchall() == [("invite_sent:s1",), ("invite_sent:s1",), ("e3",)]


@pytest.mark.parametrize("name", LAYER["metrics"])
@pytest.mark.parametrize("by", [None, *LAYER["dimensions"]])
def test_every_metric_runs_by_every_dimension(con, name, by):
    df = con.execute(metric_sql(LAYER, name, by)).df()
    assert len(df) > 5
    assert (df["value"].dropna() >= 0).all()


def test_metric_agrees_with_the_growth_report(con):
    metric = con.execute(metric_sql(LAYER, "weekly_active_users")).df().set_index("period")["value"]
    report = con.execute(
        "SELECT week, sum(active_users) AS n FROM reports.rpt_weekly_growth GROUP BY week"
    ).df()
    assert metric.to_dict() == report.set_index("week")["n"].to_dict()


def test_unknown_names_are_refused():
    with pytest.raises(ValueError, match="unknown metric"):
        metric_sql(LAYER, "vibes")
    with pytest.raises(ValueError, match="unknown dimension"):
        metric_sql(LAYER, "new_accounts", by="zodiac")
