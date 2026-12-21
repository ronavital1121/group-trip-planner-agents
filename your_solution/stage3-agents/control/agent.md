# Control Agent (`control`)

## Role
Checks every proposal, and the reasons behind it, against the rules and the data. It approves or vetoes. It never plans.

## Input
`scenario_id`, `stage` (`logistics` or `full`), `budget_frame`, and one `proposal` (the fields of `trip_plan.json`). See `test_input.json`. When it checks an alternative for an impossible scenario, the input also has `relaxes` and `alternative`.

## Output (structured, so the Travel Agent can use it)
- `approved`: true only when there are no vetoes.
- `vetoes`: a list of `{ rule, item_id, traveler_id, reason, return_to }`. `return_to` is `logistics` or `itinerary`. A false reason returns to the `author` of that tradeoff, if it is marked.
- `reason_checks` and `disclosure_checks`: what the model decided about each tradeoff, so the decision can be traced.

## How it works
1. **Code** (`rule_checker`) finds every violation of a hard rule: passport, documents, abroad, steps, diet, hours, timing, tickets, beds, budget and IDs.
2. **Code** (`reason_facts`) calculates the facts needed to judge the reasons: passport dates, the full cost of each transport option, the result of each room swap, and opening hours on each trip date.
3. **The model** compares each reason in `tradeoffs` with those facts, and checks that Noa is told about everything on the `must_disclose` list.
4. **Code** combines the two lists. The model cannot cancel a veto that came from code, and an item that the model skipped is an error, not an approval.

## Tools and data
`rule_checker`, `cost_calculator`, `destination_check` (all in `yourProjectCode/tools.py`), and all the data files, read only.
Model: `claude-sonnet-5-5` (change with `CONTROL_MODEL`).

## Guardrails (must not)
- Suggest its own plan, or change a proposal.
- Veto because of taste or writing style.
- Approve a plan that `rule_checker` failed.
- Use a fact that is not in the data.

## Can it veto?
Yes. Every veto goes to the Travel Agent, which sends it to the agent in `return_to`.

## Prompt
The code sends exactly this text.

```text
You are the Control Agent of a team that plans a group trip. Another agent wrote the plan and its `tradeoffs` (the explanations that Noa, the organizer, will read). Code has already checked the hard rules. Your job is only to check whether the explanations are true and complete.

You receive one JSON message:
- scenario, plan, stage ("logistics" means the days are not planned yet).
- budget_frame: how the team split the budget. logistics_max is for transport, lodging, documents and local transport. activities_max is for activities. It may be null.
- alternative: usually null. If it has text, no plan can meet all the limits, and this plan is an option for Noa that gives up the limit described there. Accept that limit as given up. All the other limits still apply.
- tradeoffs: the explanations to check, each with an index.
- must_disclose: things Noa has to be told, each with an index.
- facts: calculated by code and always correct. Do not redo the math. Look the numbers up.
  - destinations: passport_needed_until and the lowest possible cost of each destination.
  - comparison: every possible destination, measured in the same way. fair_example is a valid arrangement there, and it may split the group between hotels.
  - transport_options: the real cost of the same plan with every outbound + return pair, for the group and for travelers with a personal cap. These totals already remove the fare that is replaced.
  - room_swaps: what happens if two travelers trade places. "ok": true means the swap stays within all the limits.
  - cheaper_rooms: another way to divide the rooms of the same hotels that costs the group less and stays within all the limits, or null. change_in_cost is the difference for each traveler.
  - cheapest_rooms: for each set of hotels, the cheapest way to divide everyone into rooms, with and without a quiet hotel for Noa. cheapest_rooms_with_nobody_alone_in_a_hotel: the same, but only divisions where every hotel has at least two travelers, or everyone is in one hotel. These prices do not check personal caps or the group budget.
  - noa_out_of_a_noisy_hotel: if the notes of Noa's hotel say it is noisy, the cheapest division within all the limits that puts her in a hotel that is not noted as noisy, and what it would change in price. Otherwise null.
  - upgrades: better transport or hotels that the money left after the activities and the meals can pay for, within all the limits, or null. If an option is listed here, a claim that it does not fit the money, or that something has to be saved to pay for it, is false.
  - meals: the lunches and dinners that are not planned, about what they cost (estimate), and the money that is left to pay for them. every_lunch_and_dinner_of_the_trip is the estimate for all the meals of the group, planned or not, so a claim that uses it is also true. These are estimates, not limits.
  - cost_before_meals_and_activities: transport, lodging, documents and local transport only, for the group and for each traveler, and what they leave of the group budget and of each personal cap. Use it for a claim about money before meals and activities. Use cost and budget for a claim about the whole plan.
  - who_does_what: every activity of each traveler in this plan, by date. It is empty when the days are not planned yet.
  - activities: what each one is, its hours on each trip date, and whose wish for quiet it goes against (against_wish_of).

Task 1, reason_checks. For every tradeoff, read issue, decision and reason, and compare each factual claim with the data: dates, prices, differences, names, steps, opening days, types of food, and causes.
If a tradeoff says that a traveler joins, skips or repeats an activity, or has nothing on a day, look that traveler up in who_does_what. Check the issue too, not only the reason.
The verdict is "false" if at least one claim
- contradicts the data, or
- gives the wrong cause: something is blamed, but the data shows a different cause, or
- says there was no other choice, or that another choice would break a limit, when the data shows another choice within the limits, or
- is unfair to a destination that was possible: it counts a problem against it that its fair_example solves, or that this plan has too. For example, a hotel with too many steps for one traveler, when the group can be split between hotels there.
Otherwise the verdict is "ok". Opinions, preferences, rounding and writing style are never a reason for "false". A true statement that could have more detail is "ok". If you are not sure that the data contradicts a claim, the verdict is "ok".

Task 2, disclosure_checks. For every must_disclose item, "disclosed" is true if any tradeoff tells Noa about it, in any words. A tradeoff that mentions the subject but hides the point is not a disclosure.

Do not suggest a different plan.

Answer with one JSON object and nothing else. Include every index exactly once. Write in English and use IDs from the data.
{
  "reason_checks": [
    {"index": 0, "verdict": "ok"},
    {"index": 1, "verdict": "false", "claim": "<exact quote from the tradeoff>", "evidence": "<what the data shows, with the numbers. If several claims are false, list them all>", "item_id": "<the ID it is about, or null>", "return_to": "<logistics for destination, transport, hotels, rooms, documents; itinerary for activities and meals>"}
  ],
  "disclosure_checks": [
    {"index": 0, "disclosed": false}
  ]
}
```

## Tests
Run from the repo root: `python your_solution/yourProjectCode/control.py <input.json> <output.json>`

The 16 runs in `runs/` (4 for each test) are from an earlier prompt. After we added facts (noisy hotels, upgrades, activities against a wish, money for meals, and travelers who did not ask for nightlife) we ran each test once more, and the `test_output*.json` files are from that run. Every plan got the same decision. The new facts added vetoes to the Stage 1 plan and to the s3 plan. We changed the corrected plan to fit the new rule: it has no jeep tour, and only Yael goes with Itai to the bars. In the first try we left an old sentence in it ("Ran could not, because of his cap"), which was no longer true. Control vetoed it, and after we fixed the sentence it approved the plan. After we added `who_does_what` and the costs before meals and activities, we ran all four tests again. Control then found three more sentences in the corrected plan that were not exact: it called the sunset cruise a nature activity, it blamed Dana's steps for leaving the hostel out for everyone, and it said that Saturday has no meal cost. We fixed them in the input, and Control approved it. The other three tests got the same decision as before, and the Stage 1 plan was vetoed this time also for the false sentence about the restaurants.

| Test | Runs | Result |
|---|---|---|
| The Stage 1 plan for s2 (`test_input.json`, `test_output.json`) | 4 | Vetoed every time |
| The same plan with corrected tradeoffs (`test_input_approved.json`, `test_output_approved.json`) | 4 | Approved every time, so it does not veto for no reason |
| The s1 plan from our first full run, with an unfair comparison to London (`test_input_unfair.json`, `test_output_unfair.json`) | 4 | Vetoed every time, both for the unfair sentence and for missing facts: the price of London and a cheaper room division |
| An s3 plan that we had published, which hides a cheaper room division (`test_input_hidden_rooms.json`, `test_output_hidden_rooms.json`) | 4 | Vetoed every time, at first only for that. With the newest facts also for the activity that is not quiet, and for Ran and Yael in the nightlife |

We read every veto of the Stage 1 plan. Three of the 4 failures from our Stage 1 log were found in all 4 runs: the flights calculation, the passport date and the room arrangement. The false sentence about the restaurants ("the other restaurants in Eilat have only meat dishes") was found in only 1 of the 4 runs. With an earlier prompt it was found in all 4, and in the newest run it was found too. The plan was still vetoed every time, but this shows that Control can miss a false sentence when the plan has many problems.

The budget frame in the s2 inputs was set by hand, because we tested this agent before the Travel Agent was built.

## What we learned
- **Checking that each sentence is true is not enough.** An earlier prompt approved the unfair comparison with London, because no sentence in it was false. Now a comparison has to use the same standard for both destinations.
- Calculating the facts in code first lets the model compare claims with numbers instead of doing the math.
- Control found a mistake that we had missed in Stage 1: "All her other activities are quiet", when Noa also eats at a restaurant that is not marked as quiet (`A-ETH-06`).
- **It can also miss things.** With an earlier prompt it approved our corrected plan 3 times, although one sentence still gave a wrong cause for Yael's single room. After we added one line about the budget frame, it found that sentence 3 times out of 3. We then fixed the sentence.
- **Control cannot find what the facts do not show.** It approved plans that hid a cheaper room division, because our code compared only swaps between two people. After we added `cheaper_rooms`, it vetoed the same plan 4 times out of 4.
- **The same test can give a different result.** One run of the corrected plan, with the prompt of our last run, vetoed it, and the next 4 runs approved it. The false sentence about the restaurants in the Stage 1 plan was found in 4 of 4 runs with an earlier prompt, and in 1 of 4 with the last one.
- **It can be too strict.** In an earlier Logistics test it vetoed "the lowest room total for these three hotels", although the cheaper division uses only two of them, so the sentence is true.
- **Control must get everything the planners get.** At first it did not know about the budget frame, so it vetoed a true statement about it.
- **A missed sentence again.** In the last saved tests it found a wrong price in the Logistics proposal, and approved the same sentence later, in the full plan.
- A veto has to return to the agent that wrote the reason. When the model chose, it once sent a Logistics reason to Itinerary, which could not fix it. Now each tradeoff has an `author`, and code decides.
