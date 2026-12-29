# Feature brief: shared lists

*Listwise is a fictional grocery-list app. This is the page product, engineering and analytics agree on before
any code is written.*

**What we're building.** Anyone can share a grocery list. The app sends an invite link; whoever opens it can add
items to the same list. People without an account sign up first.

**Why.** Most households shop together, but the app only supports one person.

**Launch.** 6 April 2026, to everyone, on iOS, Android and web. No A/B test: a list is shared between people, so splitting users into groups
would put two halves of a household in different versions, and we don't know who lives together.

## Questions to answer

| Question | Decision it informs | Measured with |
|---|---|---|
| Do people use it after the first week? | Keep, improve or remove | `sharing_adoption` |
| Where do invites get lost? | What to build next | Invite funnel |
| Does it bring in new people? | Invest in it as a growth channel | Accounts with channel `invite` |
| Do people on shared lists stay longer? | How much to invest | Retention among equally active people |
| Does it bring in money? | Pricing of the family plan | Upgrades in the revenue bridge |

## Tracking

Four new events: `share_tapped`, `invite_sent`, `invite_opened`, `invite_accepted`. They carry a `share_id`, so
one invite can be followed from sender to receiver. The rules are in [tracking/plan.yml](../tracking/plan.yml).

The backend also records each invite sent and accepted. **When the two disagree, the backend is right.** Client
events are only used for steps the backend can't see: tapping Share, opening the invite, starting signup.
