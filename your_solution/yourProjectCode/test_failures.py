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
check("every agent works", saved=True, rounds=1)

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
control.ask_json = lambda *a: {"reason_checks": [], "disclosure_checks": []}
plan = {**{k: v for k, v in LOGISTICS.items() if k != "cost"}, "days": ITINERARY["days"], "tradeoffs": LOGISTICS["tradeoffs"] + ITINERARY["tradeoffs"]}
refuses("Control skips items that it had to check", lambda: REAL["control"]({"scenario_id": "s2", "stage": "full", "proposal": plan}))

print("\nFailed: " + ", ".join(bad) if bad else "\nAll the failure tests passed.")
sys.exit(bool(bad))
