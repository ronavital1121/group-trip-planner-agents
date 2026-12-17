# The Trip Quest: a team of agents that plans a group trip

**What we built:** a team of 4 AI agents that plans a 5-day trip for 5 people with different limits. The Travel Agent runs the team, Logistics chooses the destination, transport and hotels, Itinerary plans the days, and Control checks every proposal and can veto it. If no plan meets all the limits, the team stops and asks Noa, the organizer.

**Tool and model:** Python and the Claude Code CLI, with `claude-sonnet-5-5` for all 4 agents. The single agent of Stage 1 used `claude-haiku-5-5`. Code calculates prices and dates and checks the hard rules. The models make the choices and check the reasons.

**How to run** (details in [yourProjectCode](your_solution/yourProjectCode/README.md)):

1. Install Python 3 and the [Claude Code CLI](https://claude.com/claude-code), and log in. No API key is needed.
2. Run the team: `python your_solution/yourProjectCode/travel_agent.py s1 s2 s3 s4`
3. Check the results: `python instructions_and_data/selfValidationTool/validate.py`

## Results

| Scenario | Result | Plan for Noa |
|---|---|---|
| s1 | Eilat, 18,455 of 38,000 ILS | [Read](your_solution/outputs/for_noa/s1.md) |
| s2 | Eilat, 16,220 of 17,500 ILS | [Read](your_solution/outputs/for_noa/s2.md) |
| s3 | Eilat, 17,365 of 30,000 ILS | [Read](your_solution/outputs/for_noa/s3.md) |
| s4 | No plan meets all the limits: 3 alternatives and a question | [Read](your_solution/outputs/for_noa/s4.md) |

## Where to look

| Stage | Files |
|---|---|
| 1. Single agent | [Prompt](your_solution/stage1-single-agent/prompt.md), [failure log](your_solution/stage1-single-agent/failure-log.md) |
| 2. Team design | [Diagram](your_solution/stage2-team-design/team-diagram.md), [roles](your_solution/stage2-team-design/roles.md), [comparison with a smaller team](your_solution/stage2-team-design/comparison/README.md) |
| 3. Agents and their tests | [Logistics](your_solution/stage3-agents/logistics/agent.md), [Itinerary](your_solution/stage3-agents/itinerary/agent.md), [Control](your_solution/stage3-agents/control/agent.md) |
| 4. Travel Agent | [Definition](your_solution/stage4-travel-agent/travel-agent.md), [flow](your_solution/stage4-travel-agent/flow.md), [rules](your_solution/stage4-travel-agent/rules.md), [before and after](your_solution/stage4-travel-agent/before-after.md) |
| Output files | [Plans and traces](your_solution/outputs/) |

The challenge materials in `instructions_and_data/` belong to Place IL. © Place IL
