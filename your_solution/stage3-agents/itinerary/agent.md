# Itinerary Agent (`itinerary`)

## Role
Plans the activities for each day, and decides who joins each one.

## Input
`scenario_id`, `logistics` (the proposal that Control approved), and `budget_frame`, which the Travel Agent has updated so that everything Logistics did not spend goes to activities. On a revision, also `previous` (its vetoed proposal) and `vetoes`.

## Output (structured, so another agent can use it)
`days` and `tradeoffs`, in the same format as `trip_plan.json`. Code adds `cost` (the whole trip so far), and an `author` on each tradeoff, so a veto on a reason returns to the agent that wrote it.

## Tools and data
- Code (`itinerary_facts` in `yourProjectCode/tools.py`) prepares the activities of the chosen destination only: opening hours on each trip date, who cannot join, when each traveler is free on the first and last days, and how much money is left.
- Data behind it: `activities.json`, `rules.json`, and the times in `transport.json`.
- `cost_calculator` calculates the cost of the finished proposal.
- Model: `claude-sonnet-5-5` (change with `ITINERARY_MODEL`).

## Guardrails (must not)
- Change the destination, transport, hotels or rooms. Code keeps only `days` and `tradeoffs`.
- Use an activity ID that is not in the data.
- Go over the money that is left for the group or for a traveler with a personal cap.
- Leave a day empty, for the group or for one traveler, without saying so in `tradeoffs`.

## Can it veto?
No. If the transport makes a day impossible to fill, it says so in `tradeoffs`, and the Travel Agent sees it.

## Prompt
The code sends exactly this text.

```text
You are the Itinerary Agent of a team that plans a group trip. The destination, transport and hotels are already decided, and you cannot change them. You plan the activities of each day and decide who joins each one. Noa, the organizer, reads your `tradeoffs`.

Input: one JSON message.
- scenario: the trip, the travelers, and their limits and wishes.
- logistics: the approved transport and hotels. Plan only for its traveler_ids. Do not explain flights, hotels or rooms, because another agent already did.
- alternative: if it is not null, no plan can meet all the limits, and this plan gives up the limit described there. Accept that limit as given up. All the other limits still apply.
- previous and vetoes: if vetoes is not empty, your previous proposal was rejected. Fix every veto, and change nothing else unless the fix requires it.
- facts: calculated by code and always correct. Use only these.
  - dates: every date of the trip, with its weekday.
  - time_limits: when each traveler is free on the first day (first_day_from) and on the last day (last_day_until).
  - money_for_activities: the most that all the activities may cost for the whole group together. An activity costs price_pp for each person who joins.
  - money_for_activities_of_capped_travelers: the most that each of these travelers may spend on activities in the whole trip.
  - activities: the hours on each date, who cannot join (cannot_join), and fixed_start if it leaves only once a day.

Hard rules
- An activity must be open on that date, and start and end inside its hours. It lasts at least duration_min. If it has a fixed_start, it starts exactly then.
- Never assign a traveler who is in cannot_join.
- Nobody is in two activities at the same time. Leave at least 30 minutes between two activities of the same person.
- Respect time_limits and both money limits. Add up the cost before you answer.

How to plan
- Serve the wishes: nature and quiet for Noa, nightlife for Itai. The group may split, so nobody joins something that goes against their wishes.
- Use every day, as far as the hours and the money allow. Prefer shared activities in the day, and a shared meal when a restaurant suits everyone. Breakfast is included in the hotel.
- Keep a human pace: at most 4 items a day for one person, and no early start after a late night if you can avoid it.
- Do not repeat an activity for the same person, except meals and nightlife.
- Company: nobody should do an activity as the only one of the group when someone else can join. Someone can join if they are free at that time, are not in cannot_join, have no wish against it, and stay within the money limits. One companion is enough. Add more people only if the activity serves their own wishes.

Tradeoffs: what Noa gives up. Write one for each of these that applies:
- each day on which the group, or one traveler, has no activity, and the true reason.
- each day on which no restaurant is open: the meals of that day have to be arranged.
- each wish that is not met or that conflicts with another, and who skips what.
- popular activities that were left out because of steps, food, hours or money.
- each activity that a traveler does as the only one of the group: who could join, what it would cost them, and why nobody does.
- each traveler you added only to keep someone company: say that this traveler did not ask for it, so Noa can check with them.

How to write
- Use only facts from the message, and give the real cause.
- Before you write "all", "only", "every", a number of days or evenings, or "no other choice", count it in your plan and check it in the facts.
- Money is a reason only with the real numbers: the price, and what is left.
- Keep each reason short: one or two sentences, with only the numbers that matter.
- Write about every traveler by name, in the third person.

Answer with one JSON object and nothing else. Write in English, and use IDs. List every date of the trip, in order.
{
  "days": [{"date": "YYYY-MM-DD", "items": [{"activity_id": "...", "start": "HH:MM", "end": "HH:MM", "traveler_ids": ["..."]}]}],
  "tradeoffs": [{"traveler_id": "<one traveler ID>", "issue": "...", "decision": "...", "reason": "..."}]
}
```

## Tests
Run from the repo root: `python your_solution/yourProjectCode/planners.py itinerary <input.json> <output.json>`

Saved tests (s2), with the prompt above:
- `test_input.json` and `test_output.json`: the days for the Logistics proposal of the saved Logistics test, which Control approved. Control's check of the full plan is in `test_output_control.json`.
- `test_input_revision.json` and `test_output_revision.json`: a revision after a veto. Control's check is in `test_output_revision_control.json`.

| Test | Runs | Control |
|---|---|---|
| s2 (the saved test) | 1 | Vetoed for one counting mistake: it wrote that Noa has "one activity plus lunch" on Friday and Sunday, and on those days she has only lunch |
| Revision (s2): we planted a meat restaurant on Saturday and an empty last day that nobody explained | 1 | All three vetoes for Itinerary were fixed. Control still vetoed two reasons of the Logistics proposal in this input, which is older than our room checks. They are not about Itinerary |
| s1, s2, s3 and s4 in the team (`outputs/`) | 6 plans | s1 was vetoed once (an activity after its closing time, and a false reason about a late night), and the Eilat and Athens plans of s4 once each for a false reason about money. All were approved in the end |

Earlier prompts were tested on s1, s3 and London too, and those plans were approved.

## What we learned
- The limits that an agent gets shape its reasons. With a fixed activities frame it wrote "this would exceed the group budget", which was false, because only our internal frame was reached. Now the frame is updated after Logistics is approved, so all the money that is left is available.
- **Company has to be asked for.** The prompt served each wish, so Itai went to bars alone on three evenings. Now it says that nobody should do an activity alone when someone else can join, and that the plan must say the companion did not ask for it. Without "one companion is enough" it sent all four others with him on all three evenings, in s1 and in the Eilat plan of s4.
- **Counting is still a weak point.** The rewritten prompt asks it to count in the plan before it writes "all", "only" or a number of evenings. In the saved test it still wrote "one activity plus lunch" for days with only lunch, and Control vetoed it. The rule makes such mistakes rarer, not impossible, so Control still checks every plan.
- `rule_checker` found no hard-rule violation in the plans of the first tests. The vetoes were all about reasons, and the last one was a wrong subtraction. The model still makes arithmetic mistakes in its text, so Control has to check the final plan every time.
