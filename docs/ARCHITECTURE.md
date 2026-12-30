# How it's built

```mermaid
flowchart LR
  brief[Feature brief] --> plan[Tracking plan]
  app[App: client events] --> load{Loader checks<br>the plan}
  plan --> load
  backend[(Backend tables)] --> raw
  load -->|valid| raw[(raw)]
  load -->|broken| q[(quarantine)]
  raw --> stg[staging] --> int[intermediate] --> marts[marts] --> rpt[reports]
  marts --> metrics[Metric definitions]
  rpt --> dash[Dashboard]
  metrics --> dash --> memo[Decision memo]
```

## Layers

| Layer | Job | Tables |
|---|---|---|
| raw | What arrived, unchanged, one day at a time | `events`, `events_quarantine`, `load_log`, `accounts`, `subscription_changes`, `list_shares` |
| staging | Correct types and device clocks | `stg_*` |
| intermediate | Remove repeats, join devices to people | `int_events_deduped`, `int_device_users` (both incremental) |
| marts | Facts and dimensions anyone can query | see below |
| reports | One table per question | `rpt_weekly_growth`, `rpt_retention`, `rpt_mrr`, `rpt_journeys`, `rpt_telemetry_health` |

## Data model

```mermaid
erDiagram
  dim_users ||--o{ fct_events : does
  dim_users ||--o{ fct_sessions : has
  dim_users ||--o{ fct_user_days : "active on"
  dim_users ||--o{ fct_subscriptions : holds
  dim_users ||--o{ fct_shares : sends
  fct_sessions ||--|{ fct_events : contains
```

| Table | One row per |
|---|---|
| `dim_users` | customer account |
| `fct_events` | event |
| `fct_sessions` | run of events with no gap over 30 minutes |
| `fct_user_days` | person per day |
| `fct_subscriptions` | subscription state, with `valid_from` and `valid_to` (type 2 history) |
| `fct_shares` | invite |

## What goes wrong with telemetry, and what handles it

| Problem | In the simulation | Handled by |
|---|---|---|
| Network sends an event twice | 1.2% of events | `event_id` is reused, so repeats are dropped |
| Release fires an event three times with new ids | Android 5.2.0, two weeks | `unique_per: share_id` in the tracking plan |
| Ad blocker drops everything | 18% of web devices | Volumes from the backend; `is_tracked` keeps these people out of rates |
| Device clock is wrong | 1% of devices, up to 3 days | Count back from the server's clock by the gap between `sent_ts` and `client_ts` |
| Phone was offline | 2% of events, up to 4 days late | Partition by received day, report by event day |
| Required property missing | iOS 5.1.0, 30% of items added | Quarantine with a reason, then a [correction](corrections/ios-item-count.md) |
| Activity before signup has no user | Every signup | `int_device_users` joins device to person |
| Employees test the app | 12 accounts | Removed in `fct_events` and `dim_users` |

## Choices

- **Quarantine, not drop.** A dropped event is a silent error. A quarantined one has a reason and an owner.
- **A backfill is very late data.** Every load is a numbered batch, and each table rebuilds what later batches can change. A
  correction releases quarantined events as a batch of its own, so it needs no special path through the models.
- **A correction declares what it may change.** It lists platforms, metrics and first weeks. `pa backfill` compares every
  published number before and after, and fails if anything outside that list moved.
- **Published numbers are never overwritten.** Each publish adds a version to `published.metric_values`.
- **The tracking plan is code.** The loader turns it into SQL. Adding a rule there changes what gets loaded; there
  is no second copy to forget.
- **Rewrite what a new event can change, not just the new event.** Events, sessions and user days are incremental, but a
  late event can join two old sessions. See [SCALE.md](SCALE.md) for the rule, the test and the timings.
- **First delivery wins.** Days load in order, so an incremental run gives the same rows as a full rebuild. A test
  checks this for every table. A day that arrives out of order is refused.
- **Rates use tracked users only.** A blocked client looks the same as a person who did nothing.
- **Every week gets the same window.** Activation and acceptance count only people who have had their full 7 days.

## Limits

- The world is steadier than a real one. Expect a larger forecast error on real data. The forecast also knows when
  the campaign ends.
- If two people use one device, their activity before signup goes to the first one.
- Invited people behind an ad blocker can't be seen opening an invite, so opens are slightly too low.

## On Databricks

This repo hasn't been run on Databricks. The parts would map like this:

| Here | Databricks |
|---|---|
| Loader | Auto Loader with expectations in Lakeflow Declarative Pipelines |
| raw, staging + intermediate, marts + reports | bronze, silver, gold in Unity Catalog |
| dbt-duckdb | dbt-databricks. `epoch`, `arg_min`, `any_value`, `FILTER` and `EXCLUDE` need checking or rewriting |
| `metrics.yml` | Unity Catalog metric views |
| Static dashboard | AI/BI dashboard or a Databricks App |
