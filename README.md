# The Trip Quest: a team of agents that plans a group trip

**What we built:** a team of 4 AI agents that plans a 5-day trip for 5 people with different limits. The Travel Agent runs the team, Logistics chooses the destination, transport and hotels, Itinerary plans the days, and Control checks every proposal and can veto it. If no plan meets all the limits, the team stops and asks Noa, the organizer.

**Tool:** Python and the Claude Code CLI, with `claude-sonnet-5-5` for all 4 agents (`claude-haiku-5-5` for the single agent of Stage 1). Code calculates prices and dates and checks the hard rules. The models make the choices and check the reasons.

**How to run:** install Python 3 and the [Claude Code CLI](https://claude.com/claude-code) and log in (no API key is needed). Run `python your_solution/yourProjectCode/travel_agent.py s1 s2 s3 s4`, then check with `python instructions_and_data/selfValidationTool/validate.py`. Details are in [yourProjectCode](your_solution/yourProjectCode/README.md).

**Results and where each stage is:** [your_solution/README.md](your_solution/README.md). The challenge materials in `instructions_and_data/` belong to Place IL. © Place IL
