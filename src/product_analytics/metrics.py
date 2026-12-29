"""A small metric layer: turns a definition in metrics/metrics.yml into SQL."""

from __future__ import annotations

from pathlib import Path

import yaml

GRAINS = ("day", "week", "month")


def read_metrics(path: Path) -> dict:
    layer = yaml.safe_load(path.read_text())
    for name, m in layer["metrics"].items():
        for needed in ("owner", "description", "model", "date", "value"):
            if needed not in m:
                raise ValueError(f"{name}: every metric needs '{needed}'")
    return layer


def metric_sql(layer: dict, name: str, by: str | None = None, grain: str = "week") -> str:
    if name not in layer["metrics"]:
        raise ValueError(f"unknown metric '{name}'. Choose from: {', '.join(layer['metrics'])}")
    if by is not None and by not in layer["dimensions"]:
        raise ValueError(f"unknown dimension '{by}'. Choose from: {', '.join(layer['dimensions'])}")
    if grain not in GRAINS:
        raise ValueError(f"unknown grain '{grain}'. Choose from: {', '.join(GRAINS)}")
    m = layer["metrics"][name]
    dim = f"u.{layer['dimensions'][by]['column']} AS {by}, " if by else ""
    needs_users = m["model"] != "marts.dim_users"
    join = (
        f"\nJOIN marts.dim_users AS u ON u.user_id = m.{m.get('user', 'user_id')}"
        if by and needs_users
        else ""
    )
    if by and not needs_users:
        dim = dim.replace("u.", "m.", 1)
    value = m["value"].replace("(DISTINCT user_id)", "(DISTINCT m.user_id)")
    where = f"\nWHERE {m['where']}" if "where" in m else ""
    return (
        f"SELECT date_trunc('{grain}', m.{m['date']})::DATE AS period, {dim}{value} AS value\n"
        f"FROM {m['model']} AS m{join}{where}\nGROUP BY ALL\nORDER BY ALL"
    )
