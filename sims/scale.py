"""How long does one more day of data take as history grows, before and after incremental models?

Bigger worlds are copies of the normal one, each with its own ids, so every size has the same mix of
late events, repeats and signups. For each size: load all but one day, build, load that day, and
time the second build. Writes sims/scale.json. All three sizes take over an hour and 40 GB of disk:

    python sims/scale.py 1 10 100
    python sims/scale.py --only-after 100    # keep the "before" timings already in scale.json
"""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import duckdb

from product_analytics.load import load
from product_analytics.simulate import simulate

HERE = Path(__file__).parent
ROOT = HERE.parent
BEFORE = "dee3e05"  # the last commit where only one model was incremental
DAY_BEFORE, NEW_DAY = "2026-07-04", "2026-07-05"
IDS = {
    "accounts": ["user_id"],
    "subscription_changes": ["user_id"],
    "list_shares": ["share_id", "inviter_user_id", "invitee_user_id"],
}


def copy_world(src: Path, out: Path, times: int) -> None:
    """Write `times` copies of a world into one, each with its own ids."""
    (out / "events").mkdir(parents=True)

    def new_id(col: str) -> str:
        return f"{col}[:2] || c || '_' || {col}[3:] AS {col}"

    with duckdb.connect() as con:
        copies = f"range({times}) AS t(c)"
        for f in sorted((src / "events").glob("*.parquet")):
            con.execute(
                f"""COPY (SELECT * EXCLUDE c REPLACE (
                  {new_id("event_id")}, {new_id("device_id")}, {new_id("user_id")},
                  replace(properties, '"s_', '"s_' || c || '_') AS properties)
                FROM read_parquet('{f}'), {copies})
                TO '{out / "events" / f.name}' (FORMAT parquet)"""
            )
        for table, cols in IDS.items():
            con.execute(
                f"""COPY (SELECT * EXCLUDE c REPLACE ({", ".join(map(new_id, cols))})
                FROM read_parquet('{src / table}.parquet'), {copies})
                TO '{out / table}.parquet' (FORMAT parquet)"""
            )


def build(project: Path, db: Path) -> dict:
    """Run dbt and split the time into models and tests."""
    code = "from dbt.cli.main import cli; cli()"
    cmd = [sys.executable, "-c", code, "build", "--quiet", "--project-dir", str(project)]
    cmd += ["--profiles-dir", str(project)]
    report = project / "target" / "run_results.json"
    report.unlink(missing_ok=True)
    start = time.time()
    done = subprocess.run(cmd, env=os.environ | {"PA_DB": str(db)}, capture_output=True, text=True)
    out = {"ok": done.returncode == 0, "seconds": round(time.time() - start, 1)}
    if not out["ok"]:
        print(done.returncode, done.stdout[-1500:])
        return out
    results = json.loads(report.read_text())["results"]
    for kind in ("model", "test"):
        times = [r["execution_time"] for r in results if r["unique_id"].startswith(kind)]
        out[f"{kind}_seconds"] = round(sum(times), 1)
    return out


def measure(raw: Path, tmp: Path, projects: dict[str, Path]) -> dict:
    plan = ROOT / "tracking" / "plan.yml"
    loaded, db = tmp / "loaded.duckdb", tmp / "warehouse.duckdb"
    load(loaded, raw, plan, through=DAY_BEFORE)
    out = {}
    for name, project in projects.items():
        shutil.copy(loaded, db)
        full = build(project, db)
        load(db, raw, plan, through=NEW_DAY)
        out[name] = {"full": full, "one_day": build(project, db)}
        print(name, out[name], flush=True)
        if out[name]["one_day"]["ok"]:
            with duckdb.connect(str(db), read_only=True) as con:
                total, new = con.execute(
                    f"""SELECT count(*), count(*) FILTER (received_date = '{NEW_DAY}')
                    FROM intermediate.int_events_deduped"""
                ).fetchone()
            out |= {"events": total, "new_events": new}
        for left in tmp.glob("warehouse.duckdb*"):  # a killed run leaves its log behind
            left.unlink() if left.is_file() else shutil.rmtree(left)
    loaded.unlink()
    return out


def main() -> None:
    only_after = "--only-after" in sys.argv
    sizes = [int(a) for a in sys.argv[1:] if a.isdigit()] or [1, 10]
    file = HERE / "scale.json"
    result = json.loads(file.read_text()) if file.exists() else {"sizes": {}}
    result["machine"] = f"{os.cpu_count()} cores, {platform.machine()}"
    result["machine"] += (
        f", {os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30:.0f} GB"
    )
    with tempfile.TemporaryDirectory(dir=os.environ.get("SCALE_TMP")) as t:
        tmp = Path(t)
        old = tmp / "before"
        subprocess.run(
            ["git", "worktree", "add", "-q", "--detach", old, BEFORE], cwd=ROOT, check=True
        )
        shutil.copy(ROOT / "warehouse" / "profiles.yml", old / "warehouse")  # same memory limit
        try:
            simulate(tmp / "one")
            for n in sizes:
                copy_world(tmp / "one", tmp / "raw", n)
                print(f"{n}x", flush=True)
                projects = {"before": old / "warehouse", "after": ROOT / "warehouse"}
                if only_after:
                    del projects["before"]
                kept = result["sizes"].get(str(n), {})
                result["sizes"][str(n)] = kept | measure(tmp / "raw", tmp, projects)
                shutil.rmtree(tmp / "raw")
                file.write_text(json.dumps(result, indent=2) + "\n")
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", old], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
