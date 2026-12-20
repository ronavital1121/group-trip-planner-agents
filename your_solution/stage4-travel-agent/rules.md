# Rules for stopping, vetoes and asking a human

## Round limit
- A plan has 3 rounds at most. The limit is for the whole plan, not for each agent.
- Round 1 is the first proposal. Every veto that is returned for revision opens a new round.
- In s4 every alternative is a separate plan, so each one has its own 3 rounds.
- A veto in round 3 stops the plan. There is no round 4.
- If Control approved the full plan and money is left, the team uses one more round to ask Logistics about a better hotel or transport, if a round is left. If Control still vetoes the changed plan in round 3, the plan that was approved before is used.

## When a plan is ready (`feasible`)
All of these must be true:
1. Control approved the logistics proposal, and then the full plan. This means that no hard rule is broken, the reasons are true, what the travelers give up is written, and enough money is left for the lunches and dinners that are not planned (if the budget can pay for them at all).
2. The costs were calculated by code, not by a model.
3. The official validator's checks pass, for the plan and for the trace.

## When we stop and ask Noa (`infeasible`)
Code checks every destination against the limits, using the lowest possible cost without activities. If no destination is possible, more rounds will not help, so the team does not try to force a plan. It returns:
- `violated_constraints`: for each destination, the limit that fails and the numbers (in Hebrew, as the challenge requires).
- `alternatives`: 2 or 3 full plans that Control approved. `relaxes` says which limit each one gives up.
- `question_for_human`: one question, with the total cost of each option and what Noa gives up. It does not recommend an option.

## When we stop without an answer
Sometimes a valid plan may exist, but the team did not reach one. We do not call this `infeasible`, because that would not be true.
- Control still vetoes in round 3, or fewer than 2 alternatives were approved: no `trip_plan` is saved. The open problems are written to `yourProjectCode/needs_human/<scenario>.json`, and a person decides.
- A model gives a malformed answer twice in a row, or the official checks fail: the run of that scenario stops with an error, and no `trip_plan` is saved.

This happened twice while we worked on our last changes: once in s1, and once in the Athens alternative of s4, so no plan was saved for them. We fixed the causes and ran them again, and none of the plans that we submit stopped. In our last run s4 also stopped once, with an error, before any plan was made (see [flow.md](flow.md)). We also tested these cases with fake agents: a veto in round 3, no approved alternatives, a malformed answer, a model that does not respond, an invented activity that Control approved by mistake, an upgrade that Control vetoes, an explanation with names from our code, and an option that was hidden from Noa. No wrong plan was saved in any of them. The tests are in `yourProjectCode/test_failures.py`, and the result of the last run is in `test_failures_result.txt`.

## What Noa always sees
Code writes these, so they are never missing and the numbers are right:
- How much of the group budget is not used, or how much the plan is over it, and how much of that cannot be avoided.
- What each traveler costs, how many meals are planned, about how much the other lunches and dinners cost, and if the money that is left covers them.
- Who shares a room, that nobody was asked about it, and other ways to share for the same group price.
- If Noa sleeps in a quiet hotel apart from everyone, and all of them can stay there within the limits: the price of that, as a question to her.
- If no restaurant suits a vegetarian for a full day or more, from when until when.
- If a passport has to be renewed, that the price of the renewal is not included.
- In `question_for_human`: every option that was left out, with its lowest cost and the reason. If a destination becomes possible only when one traveler stays home, this is also mentioned, but the team does not plan it and does not suggest who.

Control vetoes a plan that does not tell her about another possible destination and a fair price for it. It also vetoes a plan that puts her in an activity that is not quiet without telling her why.

Noa does not have to read JSON. After every run, code (`noa_page.py`) turns the plan into a page with names instead of IDs: `outputs/for_noa/<scenario>.md`. No model is involved, so the page cannot say something that the plan does not. If another destination was possible, the page opens with a side-by-side comparison. If no plan meets all the limits, the page opens with a short question, which code builds from the plans and the data.

## What the team does not do
- It does not give up a limit quietly. Only Noa can give up a limit.
- It does not present a plan that Control did not approve as ready.
- It does not invent prices, activities or documents. Everything comes from the challenge data.
- It does not choose for Noa between the alternatives.
- It does not travel against the passport rule. The `passport` option means that Yael renews the passport before the trip.
- It does not book or pay for anything.

## The harness: what makes the agents safe to rely on

| Part | Where it is defined | What enforces it |
|---|---|---|
| Guardrails: what each agent must not do | `roles.md`, and "Guardrails" in every `agent.md` | Code drops any field that is not the agent's job. Control vetoes the rest |
| Grounding: only facts from the data pack | The prompts, and the facts that code prepares | The agents have no web or file access. `rule_checker` vetoes an ID that is not in the data, and code calculates the costs |
| Stopping | This file | Code counts the rounds. The model cannot add one |
| Asking a human | This file | Code decides when there is no valid plan. Noa chooses |
| Trace | `outputs/trace_<scenario>.json` | Code writes every message, and saves after each one |

## Known limits
- Control's check of the reasons is done by a model, so it can miss a false sentence. It can also check only the facts that code gives it: it approved an unfair comparison with London, and later a plan that hid a cheaper room division, until we added those facts (see `flow.md`). The hard rules are checked by code.
- Control can also be too strict, and veto a sentence that is true. That costs another round, but does not let a wrong plan through.
- The model's answers change between runs, so another run can give a different plan or a different number of vetoes.
