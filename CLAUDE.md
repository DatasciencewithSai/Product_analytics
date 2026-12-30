# CLAUDE.md

One product feature from tracking plan to decision memo, on simulated data. Python package `product_analytics`
(src layout), dbt project in `warehouse/`, static dashboard in `dashboard/`, "X-ray a number" page in `xray/`,
correction page in `backfill/`.
A/B test methods live in `experimentation_ab_testing`; observational causal methods in `causal_inference_observational`.

## Commands
- Setup: `uv venv .venv && uv pip install -p .venv -e ".[dev]"`
- Everything: `pa all` (under a minute). Steps: `pa simulate`, `pa load`, `pa build`, `pa export`
- Test: `.venv/bin/pytest -q`
- Lint/format: `.venv/bin/ruff check . && .venv/bin/ruff format --check .`
- Check the sizing (about 3 minutes): `.venv/bin/python sims/sizing.py`. Writes `sims/sizing.json`.
- Time bigger data (over an hour): `.venv/bin/python sims/scale.py 1 10 100`. Writes `sims/scale.json`.

## Rules
- `pa export` writes `dashboard/data.js`, `xray/data.js`, `docs/DECISION.md`, `docs/SCALE.md`, `docs/corrections/`, `backfill/data.js` and the results table in `README.md`. Never edit them by hand.
  Sentences around the numbers live in `export.py` and `dashboard/app.js`: reread them when the numbers change.
- New event: add it to `tracking/plan.yml` with an owner and a question, then send it.
- To repair past data, add a file to `tracking/corrections/` and run `pa backfill NAME`. Never edit loaded or published rows.
- New metric: add it to `metrics/metrics.yml`. Don't compute it again somewhere else.
- Reports read from marts, marts from intermediate. `rpt_telemetry_health` compares raw
  with clean on purpose.
- `fct_events`, `fct_sessions` and `fct_user_days` are incremental. After changing one, run `test_daily_loads_give_the_same_result_as_one_big_load`.
- Only tests may read `data/raw/truth.json`.
- Say a comparison is causal only if the design supports it.
- Fictional product, simulated data. Never commit tokens, company data or company names.
- Work on a feature branch.
