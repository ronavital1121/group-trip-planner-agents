# Team Design: Roles

The team has 4 agents: the Travel Agent (orchestrator) and 3 specialists. They share a set of code tools, so no agent does arithmetic or date math on its own.

## Roles table

| Name | Role (one sentence) | Input | Output | Tools or data | Guardrails (must not) | Veto? On what | Why it exists (which Stage 1 failure it solves) |
|---|---|---|---|---|---|---|---|
| **Travel Agent** (`travel_agent`) | Runs the team: sets the order and the budget frame, passes every message, counts rounds, and asks Noa when there is no valid plan. | The scenario, and the output of every agent. | The budget frame, and the final `trip_plan` and `trace` files. | `destination_check`, `cost_calculator`. | Must not choose hotels, transport or activities, invent a solution, ignore a veto, or go past 3 rounds. | No. It returns a vetoed proposal for revision, and decides when to stop. | Failures 1 and 4: options were hidden from Noa. It shows her the tradeoffs, and asks her when no plan meets all the constraints. |
| **Logistics Agent** (`logistics`) | Chooses the destination, transport, hotels, rooms and entry documents. | The scenario, the `destination_check` result, the budget frame, and veto reasons if there are any. | JSON: `destination`, `transport`, `lodging`, `documents`, `tradeoffs`. | `transport.json`, `hotels.json`, `rules.json`, `cost_calculator`. | Must not choose activities, use an ID that is not in the data, or state a price that did not come from `cost_calculator`. | No. | Failure 1: a wrong price difference hid the flight option. Failure 4: Noa was not told about other room arrangements, so this agent must list them in `tradeoffs`. |
| **Itinerary Agent** (`itinerary`) | Builds the activities for each day and decides who joins each one. | The scenario, the approved logistics proposal, the budget that is left, and veto reasons if there are any. | JSON: `days`, `tradeoffs`. | `activities.json` (the chosen destination only), `rules.json`, `cost_calculator`. | Must not change the destination, transport or hotels, use an ID that is not in the data, or leave a day empty without listing it in `tradeoffs`. | No. If the transport makes a day impossible to fill, it reports this to the Travel Agent. | Failure 1: the last day was empty and nobody mentioned it. Failure 3: a wrong reason for the missing Saturday meal. |
| **Control Agent** (`control`) | Checks every proposal, and the reasons behind it, against the rules and the data. | The scenario, the budget frame, and one proposal (logistics only, or the full plan). | JSON: `approved` (true or false), and a list of `vetoes`, each with `rule`, `item_id`, `traveler_id`, `reason` and `return_to`. | All data files (read only), `rule_checker`, `cost_calculator`. | Must not suggest its own plan, change a proposal, veto because of personal taste, or approve a plan that `rule_checker` failed. | **Yes.** See the list below. | Failures 2, 3 and 4: nobody checked the single agent's facts and reasons. It approved its own work. |

## Who is responsible for the budget?

1. **Before booking**, the Travel Agent sets a budget frame: how much goes to transport and lodging, and how much is kept for activities.
2. **Code** (`cost_calculator`) calculates the cost for the group and for each traveler.
3. **Control** vetoes a proposal that goes over the group budget, a personal cap or the frame.
4. After Logistics is approved, the Travel Agent updates the frame: everything that Logistics did not spend goes to activities. It may change the frame between rounds, but never the group budget or a personal cap. Only Noa can decide to go over those.

## What the Control Agent can veto

| Veto | Example | Goes back to |
|---|---|---|
| Passport or entry documents | Athens, because Yael's passport is not valid for 3 months after the trip ends | Logistics |
| Destination abroad | Eilat, when management requires a trip abroad | Logistics |
| Steps | A hotel, or an activity, with more than 10 steps for Dana | Logistics (hotel) or Itinerary (activity) |
| Diet | A meat restaurant for Itai | Itinerary |
| Opening days, hours and timing | A restaurant in Eilat on Saturday, or an activity that ends after the group must leave for the airport | Itinerary |
| Budget | A plan that costs Ran more than his cap | The agent that went over its part of the frame |
| Missing parts | A traveler with no bed, or with no return ticket | Logistics |
| Grounding | An ID that does not exist in the data files | The agent that used it |
| False or missing reason | "The other restaurants serve only meat", when in fact they are closed on Saturday | The agent that wrote it |
| Unfair comparison | London is rejected because one hotel has too many steps for Dana, when the group can be split between hotels | Logistics |

The code finds every violation except the last two. The model is needed there: it compares the written reasons with the data.

Wishes (quiet, nature, nightlife) are not hard constraints, so giving one up is not a reason for a veto. Giving one up **without saying so** in `tradeoffs` is.

## Shared code tools

These are plain code, not agents.

| Tool | What it does | Why |
|---|---|---|
| `destination_check` | Before planning starts, checks passport dates and the lowest possible cost of each destination. | Failure 2: the passport date was counted from the wrong day |
| `cost_calculator` | Calculates the cost for the group and for each traveler, and the real difference between two options. | Failure 1: the flight difference was wrong |
| `destination_comparison` | Measures every possible destination in the same way: the longest stay, and a quiet hotel for Noa. | Added after Stage 4: the team described London unfairly |
| `cheaper_rooms` | Finds the cheapest way to divide the rooms of the same hotels, with Noa still in the quiet one. | Added after a later review: the plans hid a cheaper division (failure 4 again) |
| `same_price_sharing` | Finds other ways to choose who shares a room, for the same group price. | Added after an external review: nobody had asked the travelers |
| `rule_checker` | Checks a proposal against all the hard rules: steps, diet, hours, timing, beds, tickets, budget and IDs. | Prevents broken plans. This did not happen in our Stage 1 runs, but it can |

## Why this team and not a smaller one?

- **Why not one agent?** In Stage 1 the plans were valid, but some of the reasons behind them were wrong, and the agent approved its own work. The one who checks must not be the one who plans.
- **Why are Logistics and Itinerary separate?** Activities can be planned only after the destination, the arrival time and the remaining budget are known, so this follows the order of the work. But it is a choice, not a proven advantage. We compared it with one combined planner (9 runs each): the plans were equally good, and the combined planner used about half the model calls. We had decided in advance to merge only if it was clearly better, so we kept the split. See [the comparison](comparison/README.md).
- **Why is there no Budget Agent?** Most of its work is arithmetic, and code does that better. The only decision that needs judgment is how to split the money, and the Travel Agent makes it at the start.
- **Why is there no Documents or Accessibility Agent?** Their rules are clear: a date, a fee, a number of steps. Code checks them and Control vetoes. More agents would add messages without adding judgment.
- **The risk:** Control has many responsibilities. That is why code checks the hard rules, and the model judges only the reasons. It did miss something: in our first full run it approved an unfair comparison with London. We did not add a fifth agent, because the cause was missing information: Control had no fair price for London and no instruction to compare. After we gave it both, it vetoed that plan in 4 of 4 tests. Later we found that the plans hid a cheaper room division. The cause was the same, and so was the fix. It can still miss a false reason.
