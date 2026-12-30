# Roadmap

The simulated world knows the truth. Most of what follows uses that.

## Now

- [x] One feature from tracking plan to decision memo
- [x] **X-ray a number.** Every event behind "invites rose 66%", with each cleaning step on or off
- [x] **Only process what changed.** One more day of data no longer recalculates all of history: [timings](SCALE.md)
- [x] **Correct history in the open.** Fix a bug found three weeks late, keep what was published, show exactly what moved
- [ ] **X-ray more numbers.** Active users and activation
- [ ] **Break my pipeline.** Cause a fault, see which check catches it, how fast, and what people would have believed if none did

## Next

- [ ] **Real-world mess.** A metric whose definition changes, one person on many devices,
      deletion requests, a partial outage, bots. Each becomes an X-ray switch or a fault to cause.
- [ ] **Unique counts at scale.** Daily sketches that add up to weekly and monthly users, with the error beside the exact count
- [ ] **Close the loop.** Run the invite signup test the memo asks for: assign with `experiment-assignment-engine`, read with
      `abtest`, and add a final ship or don't-ship memo.
- [ ] **Agents as users.** Some people now ask an assistant to do their shopping list. Add agent traffic to the world and the
      tracking plan (who acted, for whom, did the task succeed) and show what it does to active users, funnels and retention.
- [ ] **Ask the metrics.** An MCP server over `metrics/metrics.yml`, so an assistant gives the same number as the dashboard and
      refuses questions no metric covers.

## Later

- [ ] **The analyst exam: can an AI analyst be trusted?** Generate many worlds, each with a hidden cause: a double-firing
      release, a change in who signs up, an ad blocker, a real product problem, or nothing at all. Give an AI agent the
      warehouse and one question, such as "why did activation fall?". Score it against the truth:
  - Did it find the cause?
  - Did it cite numbers that are right?
  - Did it say "nothing happened" when nothing happened?
  - Did it admit when the data can't answer?
  - Compare the same agent with raw tables only, with the metric definitions, and with a fixed set of checks to run.
- [ ] **Rehearse the decision.** Before a launch, run many possible worlds and show how often each option wins, and which unknown
      is worth measuring first.
- [ ] **A decision log that keeps score.** Every memo records its forecast. Later, compare it with what happened: how good are
      we at sizing, and in which direction are we wrong?
- [ ] **Tracking that repairs itself.** When a release breaks the plan, an agent finds the cause, writes the fix and a test, and
      opens a pull request for a person to approve.
- [ ] Run it on Databricks
- [ ] Run it on a public clickstream dataset

## Not planned

- **AI-generated users in place of real tests.** The evidence is mixed. Worth studying here, where the truth is known, but not as
  a reason to skip a test.
