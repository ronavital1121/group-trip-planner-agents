"""The two planning agents. Each one gets a request, asks the model, and returns a structured proposal.

Usage: python your_solution/yourProjectCode/planners.py <logistics|itinerary> <input.json> <output.json>

On a revision, the request also has `previous` (the vetoed proposal) and `vetoes`.
"""
import json
import sys
from pathlib import Path

import tools
from llm import ask_json

LOGISTICS_KEYS = ("destination", "traveler_ids", "transport", "lodging", "documents", "tradeoffs")
ITINERARY_KEYS = ("days", "tradeoffs")


def ask(agent, keys, message, request):
    answer = ask_json(agent, {**message, "previous": request.get("previous"), "vetoes": request.get("vetoes", [])})
    missing = [k for k in keys if k not in answer]
    if missing:
        raise RuntimeError(f"{agent}: missing fields {missing}")
    proposal = {k: answer[k] for k in keys}  # anything outside the agent's role is dropped here
    proposal["tradeoffs"] = [dict(t, author=agent) for t in proposal["tradeoffs"]]
    return proposal


def logistics(request):
    """request: scenario_id, budget_frame, and for an alternative: traveler_ids, relaxes, only_destination, alternative."""
    scn = tools.load_scenario(request["scenario_id"])
    who, relaxes = request.get("traveler_ids"), request.get("relaxes", [])
    facts = tools.logistics_facts(scn, who, relaxes)
    if request.get("only_destination"):
        facts["options"] = {k: v for k, v in facts["options"].items() if k == request["only_destination"]}
    if not facts["options"]:
        raise ValueError("logistics: no destination is possible, so there is nothing to plan")
    proposal = ask("logistics", LOGISTICS_KEYS, {
        "scenario": scn, "traveler_ids": who or [t["id"] for t in scn["travelers"]], "alternative": request.get("alternative"),
        "requested_destination": request.get("only_destination"),
        "logistics_max": request["budget_frame"]["logistics_max"], "facts": facts}, request)
    return {**proposal, "cost": tools.cost_calculator(scn, dict(proposal, days=[]))}


def itinerary(request):
    """request: scenario_id, budget_frame, and logistics (the approved proposal)."""
    scn, base = tools.load_scenario(request["scenario_id"]), request["logistics"]
    proposal = ask("itinerary", ITINERARY_KEYS, {
        "scenario": scn, "alternative": request.get("alternative"), "logistics": {k: v for k, v in base.items() if k != "cost"},
        "facts": tools.itinerary_facts(scn, base, request.get("budget_frame"), request.get("relaxes", []))}, request)
    return {**proposal, "cost": tools.cost_calculator(scn, dict(base, days=proposal["days"]))}


if __name__ == "__main__":
    agent, source, target = sys.argv[1:4]
    result = {"logistics": logistics, "itinerary": itinerary}[agent](json.loads(Path(source).read_text(encoding="utf-8")))
    Path(target).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{agent}: saved {target}, cost {result['cost'] and result['cost']['total']}")
