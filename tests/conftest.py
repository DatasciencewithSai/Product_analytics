import json
from pathlib import Path

import duckdb
import pytest

from product_analytics.cli import backfill, build
from product_analytics.load import load, read_corrections
from product_analytics.simulate import World, simulate

ROOT = Path(__file__).parent.parent
PLAN = ROOT / "tracking" / "plan.yml"


@pytest.fixture(scope="session")
def raw(tmp_path_factory):
    out = tmp_path_factory.mktemp("data") / "raw"
    simulate(out, World(seed=11, scale=1.0))
    return out


@pytest.fixture(scope="session")
def truth(raw):
    return json.loads((raw / "truth.json").read_text())


@pytest.fixture(scope="session")
def db(raw, tmp_path_factory):
    """A warehouse built in one go."""
    path = tmp_path_factory.mktemp("full") / "warehouse.duckdb"
    load(path, raw, PLAN)
    build(path)
    return path


@pytest.fixture(scope="session")
def corrected(raw, tmp_path_factory):
    """A warehouse on the day the correction was applied, with both published versions."""
    path = tmp_path_factory.mktemp("fix") / "warehouse.duckdb"
    backfill(read_corrections(PLAN.parent / "corrections")[0], path, raw)
    return path


@pytest.fixture
def con(db):
    with duckdb.connect(str(db), read_only=True) as con:
        yield con
