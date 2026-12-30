# Product_analytics

One product feature, followed from engineering spec to business decision: event tracking, data pipeline, data
models, metric definitions, analysis, dashboard and a decision memo.

The product is a fictional shared grocery-list app. The data is simulated, with the faults real telemetry has:
duplicate events, ad blockers, wrong clocks, late arrivals and a buggy release. Because the truth is known, the
tests can check that the pipeline finds it.

## X-ray a number

"Invites rose 66%." Would you believe it? [Switch each cleaning step on and off](https://datasciencewithsai.github.io/Product_analytics/xray/)
and watch all 1,600 events behind that number find their place. Only one step is needed to see that the real rise was 3%.

[![X-ray a number](docs/xray.png)](https://datasciencewithsai.github.io/Product_analytics/xray/)

## Correct history in the open

"iOS active users fell 5% when the feature launched." They didn't: a tracking bug was hiding people, and it took three weeks to
notice. [See what was published, what was true, and which 18 of 336 numbers moved](https://datasciencewithsai.github.io/Product_analytics/backfill/)
when it was fixed. The fix has to say in advance what it may change, and the run stops if anything else moves.

[![Correcting history](docs/backfill.png)](https://datasciencewithsai.github.io/Product_analytics/backfill/)

## The dashboard

![Dashboard](docs/dashboard.png)

**Try it:** [live dashboard](https://datasciencewithsai.github.io/Product_analytics/dashboard/), or open
`dashboard/index.html` from a copy of this repo. · [Decision memo](docs/DECISION.md) ·
[How it's built](docs/ARCHITECTURE.md) · [What happens at 100 million events](docs/SCALE.md) · [Roadmap](docs/ROADMAP.md)

## What it found

<!-- results:start -->
| Question | Answer |
|---|---|
| Did invites jump in the week of 4 May? | No. Raw events say +66%; the backend says +3%. An Android release sent each invite event three times |
| Can we see everyone? | No. Ad blockers hide 16% of web invites, so invite volumes come from the backend |
| Why did activation fall in late May? | It fell from 61% to 50%. 99% of that is who signed up (a paid campaign), not the product |
| Where does the feature leak? | Invited people finish signup 38% of the time; others finish the same form 76% of the time |
| Do shared lists keep people? | Not proven. The gap is 5.2 points, or 2.9 (± 3.1) among equally active people |
| Can active users be forecast? | Yes. Off by 0.7% on four unseen weeks, against 5.4% for "same as last week" |
| What should we do next? | Fix invite signup. Sized at +51% joins a week; rerunning the simulated world with the fix gave +60% |
<!-- results:end -->

## From feature to decision

| Step | What it does | Where |
|---|---|---|
| 1. Feature brief | What engineering is building, and the questions to answer | [docs/FEATURE_BRIEF.md](docs/FEATURE_BRIEF.md) |
| 2. Tracking plan | Events, owners, types and rules, agreed before launch | [tracking/plan.yml](tracking/plan.yml) |
| 3. Collection | A simulated app sends events; its backend keeps its own records | [simulate.py](src/product_analytics/simulate.py) |
| 4. Loading | Loads day by day; events that break the plan go to quarantine with a reason | [load.py](src/product_analytics/load.py) |
| 5. Modeling | dbt: staging, intermediate, marts, reports, with 22 tests | [warehouse/](warehouse/) |
| 6. Metrics | One definition per metric, used everywhere | [metrics/metrics.yml](metrics/metrics.yml) |
| 7. Analysis | Growth, funnel, retention, revenue, diagnosis, forecast, sizing | [analysis.py](src/product_analytics/analysis.py) |
| 8. Dashboard | A static page that reads the results | [dashboard/](dashboard/) |
| 9. X-ray | Every event behind one number, with each cleaning step on or off | [xray.py](src/product_analytics/xray.py), [xray/](xray/) |
| 10. Correction | Repairs past data, keeps what was published, and shows what moved | [backfill.py](src/product_analytics/backfill.py), [corrections/](tracking/corrections/) |
| 11. Decision | A one-page memo with options, risks and a test plan | [docs/DECISION.md](docs/DECISION.md) |

## Run it

Everything runs on a laptop with DuckDB and dbt, in under a minute.

```bash
pip install -e ".[dev]"
pa all                                     # simulate, load, build, test, export
pa metric activation_rate --by channel     # any metric, by any dimension
pa backfill ios-item-count                 # on a fresh warehouse: apply a correction, see what moved
pa metric weekly_active_users --sql        # the SQL behind it
```

Load a few days at a time, as a daily job would:

```bash
pa simulate
pa load --through 2026-05-10 && pa build
pa load && pa build                        # only the new days; same result as a full rebuild
```

## Development

```bash
pytest
ruff check . && ruff format --check .
```

CI runs both, then the whole pipeline, on every push and pull request.

## Related repos

[experimentation_ab_testing](https://github.com/DatasciencewithSai/experimentation_ab_testing) analyzes the test
the memo asks for, [experiment-assignment-engine](https://github.com/DatasciencewithSai/experiment-assignment-engine)
assigns its users, and
[causal_inference_observational](https://github.com/DatasciencewithSai/causal_inference_observational) covers
launches that can't be randomized.
