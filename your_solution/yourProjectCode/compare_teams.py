"""Compare two designs: Logistics + Itinerary (team A) against one combined planner (team B).

Usage: python your_solution/yourProjectCode/compare_teams.py run     (runs whatever is missing)
       python your_solution/yourProjectCode/compare_teams.py report

Both use the same model, code facts and Control Agent, and get one revision after a veto.
"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import control
import llm
import planners
import tools

HOME = Path(__file__).resolve().parents[1] / "stage2-team-design" / "comparison"
FRAMES = {"s1": (29000, 9000), "s2": (12000, 5500), "s3": (23000, 7000)}
PLAN_KEYS = ("destination", "traveler_ids", "transport", "lodging", "documents", "days", "tradeoffs")


def timed(log, name, fn, request):
    t = time.time()
    try:
        return fn(request)
    finally:
        log.append({"call": name, "seconds": round(time.time() - t)})


def check(log, sid, stage, frame, proposal):
    proposal = {k: v for k, v in proposal.items() if k != "cost"}
    return timed(log, f"control_{stage}", control.run, {"scenario_id": sid, "stage": stage, "budget_frame": frame, "proposal": proposal})


def team_a(sid, log):
    scn, frame = tools.load_scenario(sid), dict(zip(("logistics_max", "activities_max"), FRAMES[sid]))
    vetoes = []
    request = {"scenario_id": sid, "budget_frame": frame}
    logistics = timed(log, "logistics", planners.logistics, request)
    first = check(log, sid, "logistics", frame, logistics)
    vetoes.append(first["vetoes"])
    if first["vetoes"]:
        logistics = timed(log, "logistics", planners.logistics, dict(request, previous=logistics, vetoes=first["vetoes"]))
    spent = logistics["cost"]["total"]
    frame = {"logistics_max": spent, "activities_max": scn["group_budget_ils"] - spent}
    days_request = {"scenario_id": sid, "budget_frame": frame, "logistics": logistics}
    itinerary = timed(log, "itinerary", planners.itinerary, days_request)

    def merged():
        return {**logistics, "days": itinerary["days"], "tradeoffs": logistics["tradeoffs"] + itinerary["tradeoffs"]}

    draft, result = merged(), check(log, sid, "full", frame, merged())
    vetoes.append(result["vetoes"])
    if result["vetoes"]:
        mine = {a: [v for v in result["vetoes"] if v["return_to"] == a] for a in ("logistics", "itinerary")}
        if mine["logistics"]:
            logistics = timed(log, "logistics", planners.logistics, dict(request, budget_frame=frame, previous=logistics, vetoes=mine["logistics"]))
        if mine["itinerary"]:
            itinerary = timed(log, "itinerary", planners.itinerary, dict(days_request, logistics=logistics, previous=itinerary, vetoes=mine["itinerary"]))
        result = check(log, sid, "full", frame, merged())
        vetoes.append(result["vetoes"])
    return draft, merged(), vetoes, result["approved"]


def combined_planner(request):
    scn = tools.load_scenario(request["scenario_id"])
    facts = tools.logistics_facts(scn)
    for dest, option in facts["options"].items():
        option["activities"] = tools.activity_table(scn, dest)
    prompt = re.search(r"```text\n(.*?)```", (HOME / "planner.md").read_text(encoding="utf-8"), re.S).group(1)
    answer = llm.ask_json("planner", {"scenario": scn, "traveler_ids": [t["id"] for t in scn["travelers"]], "facts": facts,
                                      "previous": request.get("previous"), "vetoes": request.get("vetoes", [])}, prompt)
    return {k: answer[k] for k in PLAN_KEYS}


def team_b(sid, log):
    request = {"scenario_id": sid}
    draft = plan = timed(log, "planner", combined_planner, request)
    result = check(log, sid, "full", None, plan)
    vetoes = [result["vetoes"]]
    if result["vetoes"]:
        plan = timed(log, "planner", combined_planner, dict(request, previous=plan, vetoes=result["vetoes"]))
        result = check(log, sid, "full", None, plan)
        vetoes.append(result["vetoes"])
    return draft, plan, vetoes, result["approved"]


def quality(sid, plan):
    """Plain counts, so that the comparison does not depend on taste."""
    scn = tools.load_scenario(sid)
    ids, dates = [t["id"] for t in scn["travelers"]], [str(d) for d in tools.trip_dates(scn)]
    joined = {i: [] for i in ids}
    for day in plan["days"]:
        for it in day["items"]:
            for i in it["traveler_ids"]:
                joined[i].append((day["date"], it["start"], it["end"], tools.WORLD.acts[it["activity_id"]]))
    late = {(i, d) for i in ids for d, _, e, _ in joined[i] if e >= "23:00"}
    category = lambda i, c: sum(a["category"] == c for *_, a in joined[i])
    cost = tools.cost_calculator(scn, plan)
    return {
        "destination": plan["destination"], "total_cost": cost["total"], "ran_cost": cost["per_traveler"]["ran"],
        "empty_person_days": sum(d not in [x[0] for x in joined[i]] for i in ids for d in dates),
        "activities_per_person_without_meals": round(sum(a["category"] != "food" for i in ids for *_, a in joined[i]) / len(ids), 1),
        "meals_per_person": round(sum(category(i, "food") for i in ids) / len(ids), 1),
        "noa_quiet_hotel": all(tools.WORLD.hotels[lo["hotel_id"]]["quiet"] for lo in plan["lodging"] for r in lo["rooms"] if "noa" in r["traveler_ids"]),
        "noa_nature": category("noa", "nature"), "itai_nightlife": category("itai", "nightlife"),
        "early_start_after_late_night": sum((i, dates[dates.index(d) - 1]) in late for i in ids for d, s, _, _ in joined[i] if s < "09:00" and d != dates[0]),
        "tradeoffs": len(plan["tradeoffs"]),
    }


def one(job):
    team, sid, n = job
    path = HOME / "runs" / f"{team}_{sid}_{n}.json"
    if path.exists():
        return f"{path.name}: exists"
    log = []
    try:
        draft, final, vetoes, approved = {"A": team_a, "B": team_b}[team](sid, log)
    except Exception as e:  # a failed run is reported, not hidden
        return f"{path.name}: ERROR {e!r}"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"team": team, "scenario_id": sid, "approved": approved, "vetoes_by_check": vetoes, "calls": log,
                                "first_draft": draft, "final": final}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return f"{path.name}: approved={approved}, vetoes={[len(v) for v in vetoes]}, calls={len(log)}"


def report():
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HOME / "runs").glob("*.json"))]
    for r in rows:
        kinds = [[v["rule"] for v in vs] for vs in r["vetoes_by_check"]]
        print(r["team"], r["scenario_id"], "approved" if r["approved"] else "NOT approved", kinds, "calls", len(r["calls"]),
              "seconds", sum(c["seconds"] for c in r["calls"]), quality(r["scenario_id"], r["final"]))


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        with ThreadPoolExecutor(6) as pool:
            for line in pool.map(one, [(t, s, n) for n in (1, 2, 3) for s in FRAMES for t in "AB"]):
                print(line, flush=True)
