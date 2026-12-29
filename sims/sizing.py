"""Was the sizing in docs/DECISION.md right? Rerun the world with each option in place and count.

Takes about three minutes. Writes sims/sizing.json. A real product gets no such check, which is why
the memo asks for an A/B test before a full launch.
"""

import json
import tempfile
from dataclasses import replace
from pathlib import Path

import pandas as pd

from product_analytics.simulate import World, simulate

HERE = Path(__file__).parent
SEEDS = range(101, 109)
OPTIONS = {
    "base": {},
    "fix": {"invite_finished": 0.57},
    "promote": {"tap_rate": World.tap_rate * 1.3},
}


def joins_per_week(world: World) -> float:
    """New accounts from invites, a week, over the last four weeks."""
    with tempfile.TemporaryDirectory() as tmp:
        simulate(Path(tmp), world)
        a = pd.read_parquet(Path(tmp) / "accounts.parquet")
    end = pd.Timestamp("2026-07-06")
    recent = a.created_at.between(end - pd.Timedelta(days=28), end, inclusive="left")
    return float((recent & a.channel.eq("invite")).sum() / 4)


runs = {
    name: [joins_per_week(replace(World(seed=s), **change)) for s in SEEDS]
    for name, change in OPTIONS.items()
}
result = {"seeds": list(SEEDS), "joins_per_week": runs}
for name in ("fix", "promote"):
    lifts = pd.Series(runs[name]) / pd.Series(runs["base"]) - 1
    result[f"{name}_lift"] = round(float(lifts.mean()), 4)
    result[f"{name}_lift_se"] = round(float(lifts.sem()), 4)
(HERE / "sizing.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
