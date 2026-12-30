# Correction: iOS numbers since April 6 were too low

*Found 2026-04-27. Owner: core-app. Written by `pa export`. The product is fictional and the data is simulated.*

**iOS did not lose active users when shared lists launched. We reported a drop. There was none.**

**What went wrong.** Since launch, iOS 5.1.0 has left out item_count when an item was added offline. Those events broke the tracking plan and went to quarantine, so people who shopped offline looked inactive.

**What we fixed.** Accept these events. Someone did add an item, so they were active. That released 5,484 events from 2,023 people.

**What we can't fix.** How many items they added. That was never sent, so it stays empty.

## What moved

18 of 336 published weekly numbers: weekly_active_users, sharing_adoption, activation_rate. Totals moved too. By platform:

| Metric | Platform | Week of | We said | Correct |
|---|---|---|---|---|
| activation_rate | ios | 2026-03-30 | 57.1% | 60.4% |
| activation_rate | ios | 2026-04-06 | 48.9% | 63.1% |
| activation_rate | ios | 2026-04-13 | 51.7% | 62.7% |
| sharing_adoption | ios | 2026-04-06 | 31.6% | 28.7% |
| sharing_adoption | ios | 2026-04-13 | 22.7% | 20.6% |
| sharing_adoption | ios | 2026-04-20 | 18.8% | 16.9% |
| weekly_active_users | ios | 2026-04-06 | 1,590 | 1,755 |
| weekly_active_users | ios | 2026-04-13 | 1,737 | 1,916 |
| weekly_active_users | ios | 2026-04-20 | 1,831 | 2,038 |

## What didn't

Android, web, every week before the ones above, and these metrics: new_accounts, invites_sent, invite_acceptance_rate, trials_started.

## What to do

If you made a call from any of the numbers above, look at it again. The old numbers are kept, so you can still see
what you saw then: `published.metric_values`, version `ios-item-count: before`.
