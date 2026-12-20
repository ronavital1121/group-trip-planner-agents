"""What happens when an agent fails? Fake agents replace the models, so no model is called and no file in outputs/ changes.

Usage: python your_solution/yourProjectCode/test_failures.py
The result of our last run is in test_failures_result.txt.
"""
import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import control
import llm
import tools
import travel_agent as ta

STAGE3 = ta.SOLUTION / "stage3-agents"
TMP = Path(tempfile.mkdtemp())
ta.OUTPUTS, ta.NEEDS_HUMAN = TMP / "outputs", TMP / "needs_human"
LOGISTICS, ITINERARY = (json.loads((STAGE3 / a / "test_output.json").read_text(encoding="utf-8")) for a in ("logistics", "itinerary"))
# A fixed division of the rooms with three travelers in the hostel, so there is always something to upgrade.
LOGISTICS["lodging"] = [{"hotel_id": h, "check_in": "2027-03-11", "check_out": "2027-03-15", "rooms": [{"room_type": k, "traveler_ids": who} for k, who in rooms]}
                        for h, rooms in (("H-ETH-1", [("double", ["noa", "dana"])]), ("H-ETH-3", [("single", ["itai"]), ("double", ["ran", "yael"])]))]
LOGISTICS["transport"] = [{"transport_id": t, "date": d, "traveler_ids": ["noa", "dana", "itai", "ran", "yael"]} for t, d in (("T-ETH-B1", "2027-03-11"), ("T-ETH-R2", "2027-03-15"))]
LOGISTICS["cost"] = tools.cost_calculator(tools.load_scenario("s2"), dict(LOGISTICS, days=[]))
# Fixed days too, so the tests do not depend on the last answer of the model: cheap days, and the same days with the jeep tour on every day.
EVERYONE = ["noa", "dana", "itai", "ran", "yael"]
item = lambda activity, start, end: {"activity_id": activity, "start": start, "end": end, "traveler_ids": EVERYONE}
ITINERARY["days"] = [{"date": f"2027-03-{11 + n}", "items": items} for n, items in enumerate((
    [item("A-ETH-04", "17:00", "19:00")], [item("A-ETH-06", "12:30", "14:00")], [item("A-ETH-01", "10:00", "13:00")],
    [item("A-ETH-06", "12:30", "14:00")], [item("A-ETH-06", "12:30", "14:00")]))]
EXPENSIVE = copy.deepcopy(ITINERARY)
for day in EXPENSIVE["days"]:
    day["items"].append(item("A-ETH-02", "08:00", "13:00"))
REAL = {"decide": ta.decide, "ask": ta.ask_json, "control": control.run, "llm": llm.ask_json, "subprocess": llm.subprocess.run}
VETO = {"approved": False, "vetoes": [{"rule": "false_reason", "item_id": None, "traveler_id": None, "reason": "fake veto", "return_to": "logistics"}]}
bad = []


def reset():
    """Every agent works. Each test then breaks one thing."""
    ta.ask_json, llm.ask_json, llm.subprocess.run = REAL["ask"], REAL["llm"], REAL["subprocess"]
    ta.decide = lambda message, check: {"logistics_max": 12000, "activities_max": 5500, "reason": "fake"}
    ta.planners.logistics = lambda request: copy.deepcopy(LOGISTICS)
    ta.planners.itinerary = lambda request: copy.deepcopy(ITINERARY)
    ta.control.run = lambda request: {"approved": True, "vetoes": []}


def report(name, ok, text):
    print(f"{'OK  ' if ok else 'BAD '} {name}: {text}")
    if not ok:
        bad.append(name)


def check(name, sid="s2", saved=False, human=False, rounds=None):
    """An old plan is put in place first, because it must not survive a failed run."""
    plan, person = ta.OUTPUTS / f"trip_plan_{sid}.json", ta.NEEDS_HUMAN / f"{sid}.json"
    ta.OUTPUTS.mkdir(exist_ok=True)
    plan.write_text("old plan", encoding="utf-8")
    person.unlink(missing_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        ta.safe_run(sid)
    trace = json.loads((ta.OUTPUTS / f"trace_{sid}.json").read_text(encoding="utf-8"))
    top = max(e["round"] for e in trace)
    ok = plan.exists() == saved and person.exists() == human and (rounds is None or top == rounds)
    report(name, ok, f"plan saved: {'yes' if plan.exists() else 'no'}, left for a human: {'yes' if person.exists() else 'no'}, highest round: {top}")


def refuses(name, fn):
    try:
        fn()
        report(name, False, "accepted")
    except Exception as e:
        report(name, True, f"refused ({type(e).__name__})")


def fails(times):
    calls = []

    def itinerary(request):
        calls.append(1)
        if len(calls) <= times:
            raise KeyError("days")
        return copy.deepcopy(ITINERARY)
    return itinerary


def extra_item(**item):
    plan = copy.deepcopy(ITINERARY)
    plan["days"][2]["items"].append({"start": "15:00", "end": "16:30", "traveler_ids": ["noa"], **item})
    return lambda request: copy.deepcopy(plan)


def choose_two(message, check_=None):
    return {"alternatives": [{"option_index": i, "logistics_max": 12000, "activities_max": 4000, "reason": "fake"} for i in (0, 1)], "not_shown": []}


def no_answer(*args, **kwargs):
    raise subprocess.TimeoutExpired("claude", 900)


reset()
check("every agent works, and Logistics is asked once about the money that is left", saved=True, rounds=2)

reset()
asked = []


def veto_the_upgrade(request):
    return copy.deepcopy(VETO) if asked else {"approved": True, "vetoes": []}


def logistics_then_upgrade(request):
    plan = copy.deepcopy(LOGISTICS)
    if request.get("upgrades"):
        asked.append(1)
    if asked:
        plan["tradeoffs"] = [dict(t, reason="not approved") for t in plan["tradeoffs"]]
    return plan


ta.planners.logistics, ta.control.run = logistics_then_upgrade, veto_the_upgrade
check("Control vetoes the upgrade in every round, so the approved plan is kept", saved=True, rounds=3)
report("the saved plan is the one that Control approved", "not approved" not in (ta.OUTPUTS / "trip_plan_s2.json").read_text(encoding="utf-8"), "checked")

reset()
refreshed = []


def another_room(request):
    plan = copy.deepcopy(LOGISTICS)
    if request.get("upgrades"):
        plan["lodging"][0]["rooms"].reverse()
        plan["lodging"].reverse()
    return plan


def itinerary_seen(request):
    refreshed.append((request["logistics_changed"], "previous" in request))
    return copy.deepcopy(ITINERARY)


ta.planners.logistics, ta.planners.itinerary = another_room, itinerary_seen
check("the hotels change after the days are planned", saved=True, rounds=2)
report("Itinerary is then asked to update its explanations", refreshed == [(False, False), (True, True)], str(refreshed))

reset()
ta.control.run = lambda request: copy.deepcopy(VETO)
check("Control vetoes in every round", human=True, rounds=3)

reset()
ta.planners.itinerary = fails(1)
check("one malformed answer, then a good one", saved=True)

reset()
ta.planners.itinerary = fails(2)
check("two malformed answers")

reset()
ta.planners.itinerary = no_answer
check("the model does not respond")

reset()
ta.planners.itinerary = extra_item(activity_id="A-ETH-99")
check("Control approves an invented activity by mistake")

reset()
ta.planners.itinerary = extra_item(activity_id="A-ETH-06")
check("Control approves a closed restaurant by mistake")

reset()
ta.decide, ta.ask_json = REAL["decide"], lambda *a: {"logistics_max": 99999, "activities_max": 1}
check("the Travel Agent sets a frame above the budget, twice")

reset()
ta.decide, ta.control.run = choose_two, lambda request: copy.deepcopy(VETO)
check("s4, no alternative is approved", "s4", human=True, rounds=3)

reset()
ta.decide, ta.ask_json = REAL["decide"], choose_two
check("s4, the Travel Agent hides an option from Noa", "s4")

reset()
ta.decide, ta.ask_json = REAL["decide"], lambda *a: {"question_for_human": "Pay 12345 ILS?"}
refuses("the question for Noa has an invented price", lambda: ta.ask_noa(tools.load_scenario("s4"), [], []))

reset()
clean = {**ITINERARY, "tradeoffs": [{"traveler_id": "noa", "issue": "x", "decision": "x", "reason": "Noa cannot join it."}]}
leak = {**ITINERARY, "tradeoffs": [{"traveler_id": "noa", "issue": "x", "decision": "x", "reason": "Noa is in cannot_join."}]}
for name, answers, good in (("once", [leak, clean], True), ("twice", [leak, leak], False)):
    queue = copy.deepcopy(answers)
    ta.planners.ask_json = lambda agent, message: queue.pop(0)
    call = lambda: ta.planners.ask("itinerary", ta.planners.ITINERARY_KEYS, {}, {})
    if good:
        report(f"an explanation for Noa uses a name from our code, {name}", not ta.planners.internal_names(call()["tradeoffs"]), "corrected")
    else:
        refuses(f"an explanation for Noa uses a name from our code, {name}", call)

reset()
about = {**ITINERARY, "tradeoffs": [{"traveler_id": "noa", "issue": "x", "decision": "x", "reason": "Athens is not possible."}]}
queue = copy.deepcopy([about, clean])
ta.planners.ask_json = lambda agent, message: queue.pop(0)
fixed = ta.planners.ask("itinerary", ta.planners.ITINERARY_KEYS, {}, {"only_destination": "ETH"})["tradeoffs"]
report("an alternative writes about a destination that Noa gets as another option", not queue and "Athens" not in fixed[0]["reason"], "corrected")

reset()
control.ask_json = lambda *a: {"reason_checks": [], "disclosure_checks": []}
plan = {**{k: v for k, v in LOGISTICS.items() if k != "cost"}, "days": ITINERARY["days"], "tradeoffs": LOGISTICS["tradeoffs"] + ITINERARY["tradeoffs"]}
refuses("Control skips items that it had to check", lambda: REAL["control"]({"scenario_id": "s2", "stage": "full", "proposal": plan}))

scn2 = tools.load_scenario("s2")
everyone_4_stars = [{"hotel_id": "H-ETH-1", "check_in": "2027-03-11", "check_out": "2027-03-15", "rooms": [
    {"room_type": "single", "traveler_ids": ["noa"]}, {"room_type": "double", "traveler_ids": ["dana", "itai"]}, {"room_type": "double", "traveler_ids": ["ran", "yael"]}]}]
found = lambda days, stage="full", **change: [v["return_to"] for v in tools.meal_vetoes(scn2, {**LOGISTICS, "days": days, **change}, stage)]
report("the hotels leave no money for the meals", set(found([], "logistics", lodging=everyone_4_stars)) == {"logistics"}, "vetoed, back to Logistics")
report("the activities leave no money for the meals", set(found(EXPENSIVE["days"])) == {"itinerary"}, "vetoed, back to Itinerary")
report("a plan that leaves enough money for the meals", not found(ITINERARY["days"]) and not found([], "logistics"), "no veto")

print("\nFailed: " + ", ".join(bad) if bad else "\nAll the failure tests passed.")
sys.exit(bool(bad))
