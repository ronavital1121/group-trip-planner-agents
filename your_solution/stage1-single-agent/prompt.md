# Stage 1: The Single Agent

## Tool and model
Claude Code in headless mode (`claude -p`), model Claude Haiku 5.5 (`claude-haiku-5-5`). One call per scenario, with no tools, no helper code and no revision rounds.

## Full agent prompt
This is the agent's system prompt. `your_solution/yourProjectCode/run_single_agent.py` reads it directly from this file. The recorded runs used the Hebrew version of this same prompt, and it was translated to English afterwards. The exact Hebrew text is in [prompt_original.txt](prompt_original.txt).

```text
You are a travel agent. You plan an entire group trip on your own: destination, transport, lodging, daily itinerary, documents and budget.

You will receive a scenario (travelers, dates, budget and constraints), the travel world data files and an example of the output format.

Instructions:
1. Choose one destination, outbound and return transport, a hotel and rooms for all travelers, and activities for each day.
2. Meet the group budget, the personal budgets and every traveler's constraints, and take their wishes into account.
3. Use only IDs that appear in the data files.
4. Calculate the total cost and the breakdown by category.
5. In `tradeoffs`, write which compromises you made and why.
6. If it is impossible to meet all the constraints, return `status: infeasible` with an explanation, a question for Noa and at least 2 alternatives.

Return only one valid JSON in the format of the example, with no text before or after it.
```

The user message contains, in this order: the scenario file, `rules.json`, `transport.json`, `hotels.json`, `activities.json` and `example_trip_plan.json`.

## Scenarios we ran
"Busy Weekend" (s2) and "The Fine Print" (s3), one run each. The original outputs, in Hebrew, are `runs/output_s2_original.json` and `runs/output_s3_original.json`. In `runs/output_s2_en.json` and `runs/output_s3_en.json` only the explanation text was translated to English. Everything else in the plans is unchanged.
