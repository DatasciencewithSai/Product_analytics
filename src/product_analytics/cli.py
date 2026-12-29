"""The `pa` command. Run it from the root of the repo."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import duckdb

from .export import export
from .load import load
from .metrics import GRAINS, metric_sql, read_metrics
from .simulate import World, simulate

ROOT = Path.cwd()
RAW, DB = ROOT / "data" / "raw", ROOT / "data" / "warehouse.duckdb"
PLAN = ROOT / "tracking" / "plan.yml"


def build(db: Path = DB, full_refresh: bool = False) -> None:
    """Run every dbt model and test."""
    from_here = ROOT / "warehouse"
    cmd = [sys.executable, "-c", "from dbt.cli.main import cli; cli()", "build", "--quiet"]
    cmd += ["--project-dir", str(from_here), "--profiles-dir", str(from_here)]
    if full_refresh:
        cmd.append("--full-refresh")
    subprocess.run(cmd, check=True, env=os.environ | {"PA_DB": str(db.resolve())})


def main() -> None:
    p = argparse.ArgumentParser(prog="pa", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("all", help="start fresh and run every step below")
    s = sub.add_parser("simulate", help="write raw events and backend tables to data/raw")
    s.add_argument("--seed", type=int, default=World.seed)
    s = sub.add_parser("load", help="load new days, checking events against the tracking plan")
    s.add_argument("--through", help="stop after this day, e.g. 2026-05-10")
    sub.add_parser("build", help="run the dbt models and tests")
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
