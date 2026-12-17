# How to run

Run everything from the repo root.

1. Install Python 3 (we used 3.13, no packages are needed) and the Claude Code CLI, and log in to it. No API key is needed, but the runs use your Claude account.
2. If `claude` is not on your PATH, copy `.env.example` to `.env` in this folder, and set `CLAUDE_BIN` to its full path.
3. Run the team: `python your_solution/yourProjectCode/travel_agent.py s1 s2 s3 s4`. This replaces the files in `your_solution/outputs/`, and a new run can give a different plan.
4. Check the results: `python instructions_and_data/selfValidationTool/validate.py`. If it crashes on Windows while printing Hebrew, set the encoding first. PowerShell: `$env:PYTHONIOENCODING="utf-8"`.

## Files

| File | What it does |
|---|---|
| `travel_agent.py` | Runs the whole team: order, rounds, stopping, trace and output files |
| `planners.py` | Runs the Logistics Agent and the Itinerary Agent |
| `control.py` | Runs the Control Agent |
| `tools.py` | Code tools: destinations, costs, rules and facts. No model is called |
| `llm.py` | Sends a message to the model. The prompts are read from the `agent.md` files |
| `noa_page.py` | Turns a plan into a readable page for Noa. No model is called |
| `test_tools.py` | Compares our rule checks with the official validator. No model is called |
| `test_failures.py` | Checks what happens when an agent fails, with fake agents. Last result: `test_failures_result.txt`. No model is called |
| `run_single_agent.py`, `check_single_agent.py` | The single agent of Stage 1 |
| `compare_teams.py` | The comparison of two team designs in Stage 2 |
