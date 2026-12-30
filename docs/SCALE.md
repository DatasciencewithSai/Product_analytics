# What happens when the data grows

*Timings come from `sims/scale.py`, on one machine with 2 cores, x86_64, 8 GB. This page is written by `pa export`.*

**The problem.** Only one model was incremental. Every daily run recalculated sessions, user days and journeys from
the first event ever collected, even when nothing new had arrived.

**The result.** With 98 million events, adding one day went from 10.4 min to 2.1 min.

| Events in history | New events that day | One day, before | One day, after | Faster | Full build, before | Full build, after |
|---|---|---|---|---|---|---|
| 1 million | 10,092 | 9 s | **7 s** | 1.3x | 13 s | 14 s |
| 10 million | 100,920 | 48 s | **18 s** | 2.7x | 69 s | 81 s |
| 98 million | 1,009,200 | 10.4 min | **2.1 min** | 4.9x | 14.9 min | 16.0 min |

## Why "just process the new rows" is wrong

A new event can change rows that are already written:

- **A late event can join two sessions into one.** A phone that was offline sends an event from two days ago. It lands
  between two sessions, and they become one.
- **A signup names the past.** Someone browses, then signs up. Everything the device did before now belongs to a person.

So each run finds the devices with news, works out the earliest moment their rows can change, and rewrites them from
there. Everything else stays. The rule is in
[rebuild_windows.sql](../warehouse/macros/rebuild_windows.sql).

**How we know it's right.** A test loads the data in five steps, with cuts a day apart in the middle of the Android bug,
and compares every mart and report with one big build, row by row. It also checks that late events did reopen sessions,
so the test can't pass by missing the hard case.

## Two attempts failed first

At 10 million events the first version of this change looked finished. At 100 million, with 4 GB of memory, it crashed
where the old code got through:

- **Sessions kept their steps in a list.** DuckDB can't move lists to disk when memory runs out. Four plain columns fixed it.
- **User days looked for changes in one big join** over every event. Finding the changed days first, then joining, fixed it.

Neither showed up at a tenth of the size with the same memory. That is the case for testing at the size you expect to reach.

## What it costs

- **A full build got a little slower:** 14.9 min before, 16.0 min after at the largest size.
- **It still isn't free.** Finding the rows to rewrite, and testing that IDs are unique, both read whole columns. That
  part grows with history. On a warehouse, partitioning by day would cut it.
- **Some changes still need a full rebuild** (`dbt build --full-refresh`): a new session rule, or an existing account
  being marked as an employee.

## What this doesn't show

- The larger sizes are copies of one simulated world with new IDs. The mix of late events and signups is the same at
  each size, but one giant customer or a very busy device would behave differently.
- Each time is one run, not an average, and repeat runs moved by up to about 20%. The gaps above are much larger than that. The
  "before" times at the largest size come from an earlier run on the same machine with the same settings.
- One machine with DuckDB is not a cluster. This shows how the design scales, not what it would cost on Databricks.
