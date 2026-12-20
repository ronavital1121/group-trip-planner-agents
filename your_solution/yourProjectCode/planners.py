"""The two planning agents. Each one gets a request, asks the model, and returns a structured proposal.

Usage: python your_solution/yourProjectCode/planners.py <logistics|itinerary> <input.json> <output.json>

On a revision, the request also has `previous` (the vetoed proposal) and `vetoes`.
"""
import json
import re
import sys
from pathlib import Path

import tools
from llm import ask_json

LOGISTICS_KEYS = ("destination", "traveler_ids", "transport", "lodging", "documents", "tradeoffs")
ITINERARY_KEYS = ("days", "tradeoffs")
CITIES = {"ETH": "Eilat", "ATH": "Athens", "LON": "London"}  # the data has only Hebrew names


def internal_names(tradeoffs):
    """Names of our own data fields in a text for Noa, such as cannot_join. She does not know them."""
    text = " ".join(str(t.get(k)) for t in tradeoffs for k in ("issue", "decision", "reason"))
    return sorted(set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", text)))


def other_destinations(tradeoffs, only):
    """Other destinations in the text of an alternative. Noa gets them as separate options, so "Athens is not possible" would contradict one of them."""
    text = " ".join(str(t.get(k)) for t in tradeoffs for k in ("issue", "decision", "reason"))
    return [city for code, city in CITIES.items() if code != only and re.search(rf"\b({code}|{city})\b", text)]


def ask(agent, keys, message, request):
    message = {**message, "previous": request.get("previous"), "vetoes": request.get("vetoes", [])}
    for _ in range(2):  # the second time only to correct the wording, before anyone else sees the proposal
        answer = ask_json(agent, message)
        missing = [k for k in keys if k not in answer]
        if missing:
            raise RuntimeError(f"{agent}: missing fields {missing}")
        proposal = {k: answer[k] for k in keys}  # anything outside the agent's role is dropped here
        names, cities = internal_names(proposal["tradeoffs"]), other_destinations(proposal["tradeoffs"], request["only_destination"]) if request.get("only_destination") else []
        vetoes = []
        if names:
            vetoes.append({"rule": "internal_name", "reason": f"The tradeoffs use {', '.join(names)}. Noa does not know these names. Write what they mean in plain words, and change nothing else."})
        if cities:
            vetoes.append({"rule": "other_destination", "reason": f"The tradeoffs write about {', '.join(cities)}. Noa gets the other destinations as separate options. Remove every sentence about them, and change nothing else."})
        if not vetoes:
            break
        message = {**message, "previous": proposal, "vetoes": vetoes}
        if message.get("upgrades"):
            message["upgrades"] = None  # already decided in the proposal
    else:
        raise RuntimeError(f"{agent}: the tradeoffs still use {names + cities}")
    proposal["tradeoffs"] = [dict(t, author=agent) for t in proposal["tradeoffs"]]
    return proposal


def logistics(request):
    """request: scenario_id, budget_frame, after an approved plan also previous and upgrades, and for an alternative: traveler_ids, relaxes, only_destination, alternative."""
    scn = tools.load_scenario(request["scenario_id"])
    who, relaxes = request.get("traveler_ids"), request.get("relaxes", [])
    facts = tools.logistics_facts(scn, who, relaxes)
    if request.get("only_destination"):
        facts = {part: {k: v for k, v in by_city.items() if k == request["only_destination"]} for part, by_city in facts.items()}
    if not facts["options"]:
        raise ValueError("logistics: no destination is possible, so there is nothing to plan")
    proposal = ask("logistics", LOGISTICS_KEYS, {
        "scenario": scn, "traveler_ids": who or [t["id"] for t in scn["travelers"]], "alternative": request.get("alternative"),
        "requested_destination": request.get("only_destination"),
        "logistics_max": request["budget_frame"]["logistics_max"], "upgrades": request.get("upgrades"), "facts": facts}, request)
    return {**proposal, "cost": tools.cost_calculator(scn, dict(proposal, days=[]))}


def itinerary(request):
    """request: scenario_id, budget_frame, logistics (the approved proposal), and logistics_changed if it changed after the days were planned."""
    scn, base = tools.load_scenario(request["scenario_id"]), request["logistics"]
    proposal = ask("itinerary", ITINERARY_KEYS, {
        "scenario": scn, "alternative": request.get("alternative"), "logistics": {k: v for k, v in base.items() if k != "cost"},
        "logistics_changed": request.get("logistics_changed", False),
        "facts": tools.itinerary_facts(scn, base, request.get("budget_frame"), request.get("relaxes", []))}, request)
    return {**proposal, "cost": tools.cost_calculator(scn, dict(base, days=proposal["days"]))}


if __name__ == "__main__":
    agent, source, target = sys.argv[1:4]
    result = {"logistics": logistics, "itinerary": itinerary}[agent](json.loads(Path(source).read_text(encoding="utf-8")))
    Path(target).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{agent}: saved {target}, cost {result['cost'] and result['cost']['total']}")
