# Is it better to split planning between two agents?

We compared our design with a smaller one before building Stage 4.

- **Team A (our design):** Logistics and Itinerary are separate agents.
- **Team B:** one combined planner does both. Its prompt joins the two prompts (`planner.md`).

Both teams used the same model (`claude-sonnet-5-5`), the same code facts and the same Control Agent, and could revise once after a veto. Each team ran 3 times on s1, s2 and s3. s4 was not included, because it has no valid plan.

**Rule, set before the runs:** merge the two agents only if the combined planner is clearly better, meaning fewer vetoes with no loss of quality. Otherwise keep the design.

## Results (9 runs for each team)

| | Team A: two planners | Team B: one planner |
|---|---|---|
| Plans approved in the end | 9 of 9 | 9 of 9 |
| Violations of a hard rule | 0 | 0 |
| Runs with at least one veto (all for a false reason) | 4 | 2 |
| Days with nothing planned at all, for any traveler | 0 | 0 |
| Days with only meals, for any traveler (out of 225: 9 plans, 5 travelers, 5 days) | 24 | 39 |
| Activities per person, without meals | 5.9 | 6.1 |
| Nights out for Itai | 3.3 | 3.8 |
| Noa in a quiet hotel, with 2 nature activities | Always | Always |
| Average plan cost (ILS) | 18,148 | 18,436 |
| Average model calls | 4.8 | 2.4 |
| Average time (seconds) | 103 | 79 |
| Average length of `tradeoffs` (words) | 828 | 642 |

## What we learned
- **The plans are equally good.** Splitting the planning did not make them better.
- **The combined planner is cheaper:** about half the model calls.
- **The difference in vetoes (4 runs against 2) is too small to be sure about.** Team A is also checked twice and writes more text, so it has more chances to get a veto.
- **We expected the split to make fixes easier, and did not see that.** In both teams the revisions left the transport and hotels unchanged.
- So what improved the plans since Stage 1 is probably not this split. The other changes were a stronger model, facts calculated by code, and a separate Control Agent. We did not test each of them alone.

## Limits
The row about days with only meals was added later, from the same saved runs. An external review noticed that our first count treated a meal as an activity. Team A did better here, but it was not one of the measures we had planned, and the sample is small.

The comparison ran before we added the fair comparison of destinations and the search for a cheaper room division, so its plans explain London in the old way, and some may hide a cheaper division. Both teams had the same facts, so it does not favor one of them.

This is a small sample. All 18 plans went to Eilat, and no run needed a hard-rule fix. The judge is our own Control Agent, which can make mistakes.

Run it: `python your_solution/yourProjectCode/compare_teams.py run`, then `report`. The full results are in `runs/`.
