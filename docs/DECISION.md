# Decision: what to do next with shared lists

*Written by `pa export` from the warehouse. The product is fictional and the data is simulated.*

**Recommendation: make it easier for invited people to finish signing up. Test it before launch.
Don't promote the Share button yet.**

## Why

- Since launch, people sent 14,358 invites that we could track.
- Of new people who start signing up from an invite, only 38% finish.
  People who arrive any other way finish the same form 76% of the time.
- Invited people who already have the app don't have this problem:
  89% of those who open an invite accept it.

## The options

| Option | Assumption | New people joining a week (now 162) |
|---|---|---|
| Fix invite signup | Closes half the gap: 38% to 57% | +82 |
| Promote the Share button | 30% more invites, of the same quality | +49 |

The fix wins if it lifts the finish rate past 49%. Below that, promoting Share is better.
Both effects multiply, so fixing signup first makes later promotion worth more.

## What would change this

- **The fix may not work.** The gap could come from who gets invited, not from the form. Only a test can tell.
- **Test plan:** randomize invites and measure the finish rate. Finding a 5-point rise needs 1,509
  people an arm, or about 8 weeks at 412 signup starts a week.
- **Stop if** 7-day activation of invited people drops. It is 54% now.

## What we are not claiming

- **That shared lists improve retention.** Among equally active people the gap is
  2.9 points (± 3.1), and people who share may differ in other ways.
- **That invites jumped in May.** Raw events rose 66% in the week of 4 May. The backend rose
  3%. An Android release fired the event three times.
- **That the product got worse in late May.** Activation fell from 61% to 50% because a paid
  campaign brought people who activate 35% of the time. Other channels barely moved.

## Was the sizing right?

A real team can't check this. A simulated one can: `sims/sizing.py` reruns the world 8 times with
each option in place from launch.

| Option | Sized | Simulated |
|---|---|---|
| Fix invite signup | +51% | +60% (± 9 points) |
| Promote the Share button | +30% | +40% (± 6 points) |

The order was right. Both came out higher than sized, because people who join also send invites, which the
sizing leaves out.
