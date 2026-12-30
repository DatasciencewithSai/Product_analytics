"""The `pa` command. Run it from the root of the repo."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb

from .backfill import check, compare, moved, publish
from .export import export
from .load import load, read_corrections, release
from .metrics import GRAINS, metric_sql, read_metrics
from .simulate import World, simulate

ROOT = Path.cwd()
RAW, DB = ROOT / "data" / "raw", ROOT / "data" / "warehouse.duckdb"
PLAN = ROOT / "tracking" / "plan.yml"
CORRECTIONS = ROOT / "tracking" / "corrections"


def build(db: Path = DB, full_refresh: bool = False) -> None:
    """Run every dbt model and test."""
    from_here = ROOT / "warehouse"
    cmd = [sys.executable, "-c", "from dbt.cli.main import cli; cli()", "build", "--quiet"]
    cmd += ["--project-dir", str(from_here), "--profiles-dir", str(from_here)]
    if full_refresh:
        cmd.append("--full-refresh")
    subprocess.run(cmd, check=True, env=os.environ | {"PA_DB": str(db.resolve())})


def backfill(correction: dict, db: Path = DB, raw: Path = RAW) -> list[dict]:
    """Publish, correct, publish again, and stop if a number moved that shouldn't have.

    No new day is loaded in between, so every difference comes from the correction.
    """
    name = correction["name"]
    load(db, raw, PLAN, through=str(date.fromisoformat(correction["found_on"]) - timedelta(1)))
    build(db)
    with duckdb.connect(str(db)) as con:
        if con.execute("SELECT 1 FROM raw.correction_log WHERE name = ?", [name]).fetchone():
            raise ValueError(f"{name} is already applied")
        publish(con, ROOT, f"{name}: before")
        release(con, correction)
    build(db)
    with duckdb.connect(str(db)) as con:
        publish(con, ROOT, f"{name}: after")
        rows = compare(con, f"{name}: before", f"{name}: after")
    check(rows, correction)
    return rows


def main() -> None:
    p = argparse.ArgumentParser(prog="pa", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("all", help="start fresh and run every step below")
    s = sub.add_parser("simulate", help="write raw events and backend tables to data/raw")
    s.add_argument("--seed", type=int, default=World.seed)
    s = sub.add_parser("load", help="load new days, checking events against the tracking plan")
    s.add_argument("--through", help="stop after this day, e.g. 2026-05-10")
    sub.add_parser("build", help="run the dbt models and tests")
    s = sub.add_parser("backfill", help="apply a correction and show which published numbers moved")
    s.add_argument("correction", help="a file name in tracking/corrections, without .yml")
    sub.add_parser("export", help="write the dashboard data and the docs")
    s = sub.add_parser(
        "metric", help="print one metric, e.g. pa metric activation_rate --by channel"
    )
    s.add_argument("name")
    s.add_argument("--by")
    s.add_argument("--grain", choices=GRAINS, default="week")
    s.add_argument("--sql", action="store_true", help="print the SQL instead")
    args = p.parse_args()
    if not PLAN.exists():
        p.error("run this from the root of the product_analytics repo")

    if args.cmd in ("all", "simulate"):
        truth = simulate(RAW, World(seed=getattr(args, "seed", World.seed)))
        print(f"simulated {truth['accounts']:,} accounts")
        for old in DB.parent.glob("warehouse.duckdb*"):  # new data needs a new warehouse
            old.unlink()
    if args.cmd in ("all", "backfill"):
        corrections = read_corrections(CORRECTIONS)
        if args.cmd == "backfill":
            corrections = [c for c in corrections if c["name"] == args.correction]
            if not corrections:
                p.error(f"no correction called '{args.correction}'")
        for c in corrections:
            try:
                rows = backfill(c)
            except ValueError as e:
                sys.exit(str(e))
            n = sum(map(moved, rows))
            print(f"{c['name']}: {n} of {len(rows)} published numbers moved, all of them expected")
    if args.cmd in ("all", "load"):
        print(f"loaded {load(DB, RAW, PLAN, getattr(args, 'through', None))} days")
    if args.cmd in ("all", "build"):
        build()
        print("built and tested the models")
    if args.cmd in ("all", "export"):
        export(DB, ROOT)
        print("wrote dashboard/data.js, docs/DECISION.md and the README results")
    if args.cmd == "metric":
        try:
            layer = read_metrics(ROOT / "metrics" / "metrics.yml")
            sql = metric_sql(layer, args.name, args.by, args.grain)
        except ValueError as e:
            p.error(str(e))
        if args.sql:
            print(sql)
        else:
            with duckdb.connect(str(DB), read_only=True) as con:
                print(con.execute(sql).df().to_string(index=False))


if __name__ == "__main__":
    main()
