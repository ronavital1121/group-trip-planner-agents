"""The Control Agent: code checks the hard rules, the model checks the reasons.

Usage: python your_solution/yourProjectCode/control.py <input.json> <output.json>
"""
import json
import sys
from pathlib import Path

import tools
from llm import ask_json

VERDICTS = {"ok", "false"}


def run(request):
    """request: scenario_id, stage ('logistics' or 'full'), budget_frame, proposal, and for an alternative: relaxes, alternative."""
    scn, plan = tools.load_scenario(request["scenario_id"]), request["proposal"]
    stage, relaxes = request.get("stage", "full"), request.get("relaxes", [])
    vetoes = tools.rule_checker(scn, plan, request.get("budget_frame"), stage, relaxes)
    if any(v["rule"] == "grounding" for v in vetoes):
        # Facts cannot be calculated for things that do not exist. Fix those first.
        return {"approved": False, "vetoes": vetoes, "reason_checks": None, "disclosure_checks": None}

    vetoes += tools.meal_vetoes(scn, plan, stage, relaxes)
    facts = tools.reason_facts(scn, plan, stage, relaxes)
    tradeoffs = plan.get("tradeoffs", [])
    answer = ask_json("control", {
        "stage": stage, "scenario": scn, "alternative": request.get("alternative"), "budget_frame": request.get("budget_frame"),
        "plan": {k: plan.get(k) for k in ("destination", "traveler_ids", "transport", "lodging", "documents", "days")},
        "tradeoffs": [{"index": n, **t} for n, t in enumerate(tradeoffs)],
        "must_disclose": [{"index": n, "what": d["what"]} for n, d in enumerate(facts.pop("must_disclose"))],
        "facts": facts,
    })
    reasons, disclosures = answer["reason_checks"], answer["disclosure_checks"]
    needed = tools.must_disclose(scn, plan, stage, relaxes)
    # The model must cover everything. An item it skipped is an error, not an approval.
    if {r["index"] for r in reasons} != set(range(len(tradeoffs))) or {d["index"] for d in disclosures} != set(range(len(needed))):
        raise RuntimeError("control: the model did not check every item")
    if any(r["verdict"] not in VERDICTS for r in reasons):
        raise RuntimeError("control: unknown verdict")
    for r in reasons:
        if r["verdict"] == "false":
            vetoes.append({"rule": "false_reason", "item_id": r.get("item_id"), "traveler_id": tradeoffs[r["index"]].get("traveler_id"),
                           "reason": f"tradeoffs[{r['index']}] says \"{r['claim']}\". {r['evidence']}", "return_to": tradeoffs[r["index"]].get("author") or r["return_to"]})
    for d in disclosures:
        if not d["disclosed"]:
            n = needed[d["index"]]
            vetoes.append({"rule": "missing_reason", "item_id": None, "traveler_id": n["traveler_id"],
                           "reason": f"not mentioned in tradeoffs: {n['what']}", "return_to": n["return_to"]})
    return {"approved": not vetoes, "vetoes": vetoes, "reason_checks": reasons, "disclosure_checks": disclosures}


if __name__ == "__main__":
    result = run(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    Path(sys.argv[2]).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("approved:", result["approved"])
    for v in result["vetoes"]:
        print(f"- [{v['rule']} -> {v['return_to']}] {v['reason']}")
