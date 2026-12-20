"""The Travel Agent (orchestrator): runs the whole team on a scenario, with no manual steps.

Usage: python your_solution/yourProjectCode/travel_agent.py s1 s2 s3 s4
Writes trip_plan_<id>.json, trace_<id>.json and a readable page (for_noa/<id>.md) to your_solution/outputs/.

The order, the rounds, the stop conditions and the trace are code. The model makes three
decisions: the budget frame, which alternatives to show, and the question for Noa.
"""
import copy
import json
import re
import subprocess
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import control
import noa_page
import planners
import tools
from llm import ask_json, claude_bin

SOLUTION = Path(__file__).resolve().parents[1]
OUTPUTS = SOLUTION / "outputs"
NEEDS_HUMAN = Path(__file__).with_name("needs_human")
MAX_ROUNDS = tools.official.MAX_ROUNDS  # 3
CITY_NAMES = {"ETH": "Eilat", "ATH": "Athens", "LON": "London"}  # the data has only Hebrew names
LIMIT_NAMES = {"budget": "the group budget", "passport": "travelling with today's passports", "abroad_only": "a trip abroad", "everyone_travels": "everyone coming"}
PLAN_FIELDS = ("destination", "traveler_ids", "transport", "lodging", "days", "documents")


class Trace(list):
    """Every message in the team, in order."""

    def __init__(self, path):
        super().__init__()
        self.path = path

    def add(self, agent, action, summary, round_, to=None, **extra):
        self.append({"step": len(self) + 1, "agent": agent, "to": to, "action": action, "summary": summary, "round": round_, **extra})
        write(self.path, self)  # saved after every message, so a crash does not lose the history
        print(f"[{self.path.stem}] {len(self)}. round {round_} {agent} -> {to}: {action}. {summary[:160]}", flush=True)


def write(path, data):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def retry(fn, *args):
    """One more try if a model answer is malformed. A second failure stops the run."""
    try:
        return fn(*args)
    except (RuntimeError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
        print(f"retrying after: {e!r}", flush=True)
        return fn(*args)


# ---------------------------------------------------------------- decisions of the model

def decide(message, check):
    """Ask the Travel Agent's model, and check the answer in code. One correction is allowed."""
    prompt = re.search(r"```text\n(.*?)```", (SOLUTION / "stage4-travel-agent" / "travel-agent.md").read_text(encoding="utf-8"), re.S).group(1)
    for _ in range(2):
        answer = ask_json("travel_agent", message, prompt)
        problem = check(answer)
        if not problem:
            return answer
        message = dict(message, your_last_answer=answer, problem_to_fix=problem)
    raise RuntimeError(f"travel_agent: {problem}")


def frame_problem(scn, frame, lowest, relaxes=(), meals=0):
    """meals: what the lunches and dinners cost, and a little for activities. 0 if the budget cannot pay for them anyway."""
    try:
        a, b = int(frame["logistics_max"]), int(frame["activities_max"])
    except (KeyError, TypeError, ValueError):
        return "logistics_max and activities_max must be numbers"
    if a < lowest:
        return f"logistics_max must be at least {lowest}"
    if b <= 0:
        return "activities_max must be more than 0"
    if b < meals:
        return f"activities_max must be at least {meals}, to pay for every lunch and dinner and for some activities"
    if a + b > scn["group_budget_ils"] and "budget" not in relaxes:
        return f"the two numbers are more than the group budget of {scn['group_budget_ils']}"
    return None


def money_to_keep(scn, dest, lowest, traveler_ids=None, relaxes=()):
    """What activities_max has to cover in this destination, or 0 if even the cheapest trip does not leave that much."""
    meals = tools.main_meals(scn, dest, traveler_ids)
    need = sum(m["meals"] * m["price_of_one"] for m in meals.values()) + tools.MIN_ACTIVITIES_PP * len(meals)
    return need if "budget" not in relaxes and lowest + need <= scn["group_budget_ils"] else 0


def logistics_floor(scn, dest, lowest, traveler_ids=None, relaxes=()):
    """The least that logistics_max may be: enough for full days and company, if the budget can pay for that and for what activities_max has to cover."""
    fair = tools.fair_logistics_cost(scn, dest, traveler_ids, relaxes)
    rest = money_to_keep(scn, dest, lowest, traveler_ids, relaxes) or tools.MIN_ACTIVITIES_PP * len(traveler_ids or scn["travelers"])
    return fair if "budget" not in relaxes and fair + rest <= scn["group_budget_ils"] else lowest


# ---------------------------------------------------------------- one plan, up to 3 rounds

def summary_of_logistics(p):
    hotels = "; ".join(f"{lo['hotel_id']}: " + ", ".join(f"{r['room_type']} ({' + '.join(r['traveler_ids'])})" for r in lo["rooms"]) for lo in p["lodging"])
    legs = " and ".join(dict.fromkeys(t["transport_id"] for t in p["transport"]))
    docs = f" Documents: {', '.join(d['doc_id'] for d in p['documents'])}." if p["documents"] else ""
    cost = f" Cost so far: {p['cost']['total']} ILS." if p["cost"] else ""
    return f"{p['destination']}, {legs}. {hotels}.{docs}{cost}"


def summary_of_itinerary(p):
    days = "; ".join(f"{d['date']}: {', '.join(i['activity_id'] for i in d['items']) or 'free'}" for d in p["days"])
    return f"{days}." + (f" Total cost: {p['cost']['total']} ILS." if p["cost"] else "")


def make_plan(scn, frame, trace, label="", option=None):
    """Runs Logistics, Itinerary and Control. Returns (approved, plan, last vetoes)."""
    sid, relaxes = scn["scenario_id"], option["relaxes"] if option else []
    if "budget" in relaxes:  # here the split is only our estimate, so a small price difference must not decide for Logistics. The total stays the same
        spare = frame["activities_max"] // 10
        frame = {"logistics_max": frame["logistics_max"] + spare, "activities_max": frame["activities_max"] - spare}
    ceiling = frame
    base = {"scenario_id": sid, "relaxes": relaxes, "alternative": option and option["text"]}
    if option:
        base.update(traveler_ids=option["traveler_ids"], only_destination=option["destination"])
    round_, logistics, itinerary = 1, None, None

    def say(agent, action, text, to, **extra):
        trace.add(agent, action, label + text, round_, to, **extra)

    def control_says(stage):
        plan = {k: v for k, v in logistics.items() if k != "cost"}
        if stage == "full":
            plan.update(days=itinerary["days"], tradeoffs=logistics["tradeoffs"] + itinerary["tradeoffs"])
        say("travel_agent", "propose", f"Passes the {'full plan' if stage == 'full' else 'logistics proposal'} to Control for checking.", "control")
        result = retry(control.run, {**base, "stage": stage, "budget_frame": frame, "proposal": plan})
        if result["approved"]:
            say("control", "approve", f"The {'full plan' if stage == 'full' else 'logistics proposal'} meets the rules, and its reasons are true.", "travel_agent")
        else:
            text = " | ".join(f"{v['rule']}: {v['reason']}" for v in result["vetoes"])
            say("control", "veto", f"{len(result['vetoes'])} problem(s). {text}", "travel_agent", vetoes=result["vetoes"])
        return result["vetoes"]

    def ask_logistics(vetoes=(), better=None):
        nonlocal logistics
        request = {**base, "budget_frame": ceiling}
        if vetoes:
            say("travel_agent", "revise", f"Returns the proposal to Logistics with {len(vetoes)} veto reason(s).", "logistics")
            request.update(previous=logistics, vetoes=vetoes)
        elif better:
            say("travel_agent", "revise", f"The plan is approved and {better['left_of_group_budget']} ILS of the group budget is free after the meals that are not planned. Asks Logistics once if a better option is worth it: "
                f"{len(better['transport'])} for transport, {len(better['lodging'])} for hotels.", "logistics", upgrades=better)
            request.update(previous=logistics, upgrades=better)
        else:
            say("travel_agent", "propose", f"Asks Logistics for transport, hotels and documents, up to {ceiling['logistics_max']} ILS.", "logistics")
        logistics = retry(planners.logistics, request)
        say("logistics", "revise" if vetoes or better else "propose", summary_of_logistics(logistics), "travel_agent")

    def update_frame():
        """What Logistics did not spend goes to activities. With a relaxed budget, the Travel Agent's ceiling stays."""
        nonlocal frame
        spent = logistics["cost"]["total"]
        total = sum(ceiling[k] for k in ("logistics_max", "activities_max")) if "budget" in relaxes else scn["group_budget_ils"]
        frame = {"logistics_max": spent, "activities_max": total - spent}

    def ask_itinerary(vetoes=(), refresh=False):
        """refresh: the hotels or the prices changed after the days were planned, so the explanations may have old numbers."""
        nonlocal itinerary
        request = {**base, "budget_frame": frame, "logistics": logistics, "logistics_changed": refresh}
        if vetoes:
            say("travel_agent", "revise", f"Returns the days to Itinerary with {len(vetoes)} veto reason(s).", "itinerary")
            request.update(previous=itinerary, vetoes=vetoes)
        elif refresh:
            say("travel_agent", "revise", f"The logistics changed, and {frame['activities_max']} ILS is now the most for activities. Asks Itinerary to update its explanations before Control checks them.", "itinerary")
            request.update(previous=itinerary)
        else:
            say("travel_agent", "propose", f"Passes the approved logistics to Itinerary, with {frame['activities_max']} ILS for activities.", "itinerary")
        itinerary = retry(planners.itinerary, request)
        say("itinerary", "revise" if vetoes or refresh else "propose", summary_of_itinerary(itinerary), "travel_agent")

    def stop(vetoes):
        say("travel_agent", "escalate", f"Stops. Control did not approve the plan after {MAX_ROUNDS} rounds. Nothing is presented as ready.", "noa")
        return False, None, vetoes

    ask_logistics()
    while vetoes := control_says("logistics"):
        if round_ == MAX_ROUNDS:
            return stop(vetoes)
        round_ += 1
        ask_logistics(vetoes)

    def check_full_plan():
        """Control checks the full plan until it approves. Returns the vetoes that are still open after the last round."""
        nonlocal round_
        while vetoes := control_says("full"):
            if round_ == MAX_ROUNDS:
                return vetoes
            round_ += 1
            revise(vetoes)
        return []

    def revise(vetoes):
        nonlocal frame
        changed = False
        for_logistics = [v for v in vetoes if v["return_to"] == "logistics"]
        for_itinerary = [v for v in vetoes if v["return_to"] == "itinerary"]
        if for_logistics:
            old = logistics
            frame = ceiling
            ask_logistics(for_logistics)
            update_frame()
            if logistics["destination"] != old["destination"]:
                ask_itinerary()  # the old days belong to another city
                return
            changed = is_changed(old)
        if for_itinerary or changed:
            ask_itinerary(for_itinerary, refresh=changed)

    def is_changed(old):
        return any(logistics[k] != old[k] for k in ("transport", "lodging", "documents"))

    update_frame()
    ask_itinerary()
    if vetoes := check_full_plan():
        return stop(vetoes)

    # The frame was set before anyone knew what the activities cost. So now, once: can the money that is left buy something better?
    full = {**logistics, "days": itinerary["days"]}
    better = tools.upgrades(scn, full, relaxes)
    if better and round_ < MAX_ROUNDS:
        approved = copy.deepcopy((logistics, itinerary))
        legs = sorted(t["transport_id"] for t in logistics["transport"])
        activities = tools.cost_calculator(scn, full)["by_category"]["activities"]
        ceiling = frame = {"logistics_max": scn["group_budget_ils"] - activities, "activities_max": activities}
        round_ += 1
        ask_logistics(better=better)
        update_frame()
        if logistics["destination"] != full["destination"] or sorted(t["transport_id"] for t in logistics["transport"]) != legs:
            ask_itinerary()  # the hours of the first and last days changed
        elif is_changed(approved[0]):
            ask_itinerary(refresh=True)  # the days stay, but what is left for activities changed
        if check_full_plan():
            logistics, itinerary = approved
            say("travel_agent", "revise", "Control did not approve the changed plan in the rounds that were left. Goes back to the plan that Control approved before.", "team")

    tradeoffs = [{k: v for k, v in t.items() if k != "author"} for t in logistics["tradeoffs"] + itinerary["tradeoffs"]]
    plan = {**logistics, "days": itinerary["days"]}
    cost = tools.cost_calculator(scn, plan)
    say("travel_agent", "approve", f"The plan is ready. Total cost: {cost['total']} ILS.", "noa")
    return True, {**{k: plan[k] for k in PLAN_FIELDS}, "tradeoffs": tradeoffs + tools.money_notes(scn, plan, relaxes) + tools.other_notes(scn, plan, relaxes),
                  "budget": {"total": cost["total"], "by_category": cost["by_category"]}}, []


# ---------------------------------------------------------------- no valid plan

def violated_constraints(scn):
    """In Hebrew, as the challenge requires. Built from the calculated facts, so the numbers are right."""
    names, out = {t["id"]: t for t in scn["travelers"]}, []
    for dest, result in tools.destination_check(scn).items():
        city, parts = tools.RULES["destinations"][dest]["name"], []
        for p in result["problems"]:
            who = " ו".join(names[i]["name"] for i in p.get("traveler_ids", []))
            if p["rule"] == "passport":
                expires = ", ".join(names[i]["passport_expires"] for i in p["traveler_ids"])
                parts.append(f"הדרכון של {who} תקף עד {expires}, ונדרש תוקף עד {result['passport_needed_until']} לפחות")
            elif p["rule"] == "abroad_only":
                parts.append("ההנהלה דורשת יעד בחו\"ל, והיעד הזה בארץ")
            elif p["rule"] == "budget":
                parts.append(f"העלות הנמוכה ביותר, בלי פעילויות, היא {result['lowest_cost_without_activities']} ש\"ח, והתקציב הקבוצתי הוא {scn['group_budget_ils']} ש\"ח")
            else:
                parts.append(f"העלות הנמוכה ביותר גבוהה מהתקרה האישית של {who}")
        out.append(f"{city} ({dest}): " + "; ".join(parts))
    return out


def alternative_text(scn, option, frame):
    """What the agents are told about the limit that this plan gives up."""
    parts = []
    for r in option["relaxes"]:
        if r == "budget":
            parts.append(f"Noa might go over the group budget of {scn['group_budget_ils']} ILS. The personal caps still apply. This plan may cost up to {frame['logistics_max'] + frame['activities_max']} ILS, so keep it as low as is reasonable. Our team set this amount, not Noa, so do not present it to her as a limit.")
        elif r == "abroad_only":
            parts.append("Noa might ask management to give up the rule that the trip must be abroad.")
        elif r == "passport":
            who = ", ".join(f"{t['id']} (expires {t['passport_expires']})" for t in scn["travelers"] if t["id"] in option["blocked_by_passport"])
            parts.append(f"This plan works only if the passport is renewed before the trip: {who}. The new passport must be valid until {option['passport_needed_until']}. Nobody travels against the passport rule.")
        elif r == "everyone_travels":
            parts.append(f"Not everyone travels. Left out: {', '.join(option['left_out'])}. The passport of {', '.join(option['blocked_by_passport'])} is not valid for this destination.")
    return " ".join(parts)


def plan_alternatives(scn, trace):
    options = tools.relaxation_options(scn)
    if len(options) < 2:
        raise RuntimeError("fewer than 2 ways to relax the limits, a human has to look at this scenario")
    least = [{"logistics_max": logistics_floor(scn, o["destination"], o["lowest_cost_without_activities"], o["traveler_ids"], o["relaxes"]),
              "activities_max": money_to_keep(scn, o["destination"], o["lowest_cost_without_activities"], o["traveler_ids"], o["relaxes"]) or 1} for o in options]
    details = [{"option_index": n, **o, "least_frame": least[n], "prices": tools.logistics_facts(scn, o["traveler_ids"], o["relaxes"])["options"][o["destination"]]}
               for n, o in enumerate(options)]

    def problem(answer):
        chosen = answer.get("alternatives") or []
        index = [c.get("option_index") for c in chosen]
        if not 2 <= len(set(index)) == len(index) <= 3 or not set(index) <= set(range(len(options))):
            return f"choose 2 or 3 different option_index values from 0 to {len(options) - 1}"
        for c in chosen:
            o = options[c["option_index"]]
            low = least[c["option_index"]]
            bad = frame_problem(scn, c, low["logistics_max"], o["relaxes"], low["activities_max"])
            if bad:
                return f"option {c['option_index']}: {bad}"
        left_out = {c.get("option_index") for c in answer.get("not_shown") or [] if c.get("reason")}
        if left_out != set(range(len(options))) - set(index):
            return "not_shown must have every option that you did not choose, and only those, each with a reason"

    answer = decide({"task": "choose_alternatives", "scenario": scn, "options": details}, problem)
    chosen = answer["alternatives"]
    trace.add("travel_agent", "propose", "The team will prepare full plans for these options: " + " | ".join(
        f"{options[c['option_index']]['destination']}, giving up {', '.join(options[c['option_index']]['relaxes'])}: {c['reason']}" for c in chosen), 1, "noa")

    def describe(o):
        people = f" without {', '.join(i.capitalize() for i in o['left_out'])}" if o["left_out"] else ""
        limits = ", ".join(LIMIT_NAMES[r] for r in o["relaxes"])
        return f"{CITY_NAMES.get(o['destination'], o['destination'])}{people} (gives up {limits}), from {o['lowest_cost_without_activities']} ILS before activities"

    not_shown = [f"{describe(options[c['option_index']])}. Reason: {c['reason']}" for c in answer.get("not_shown") or []]
    queue = [(options[c["option_index"]], {k: int(c[k]) for k in ("logistics_max", "activities_max")}) for c in chosen]
    done = []
    for n, (option, frame) in enumerate(queue, 1):
        option = {**option, "text": alternative_text(scn, option, frame)}
        approved, plan, _ = make_plan(scn, frame, trace, f"[Alternative {n}: {option['destination']}, gives up {', '.join(option['relaxes'])}] ", option)
        if approved:
            done.append({"relaxes": option["relaxes"], **plan})
        else:
            not_shown.append(f"{describe(option)}. Reason: the team did not reach an approved plan for it.")
    if len(done) < 2:
        return None, not_shown
    return done, not_shown


def ask_noa(scn, alternatives, violated):
    message = {"task": "ask_noa", "scenario": scn, "violated_constraints": violated, "alternatives": [
        {"destination": a["destination"], "relaxes": a["relaxes"], "traveler_ids": a["traveler_ids"], "total_cost": a["budget"]["total"],
         "above_group_budget": max(0, a["budget"]["total"] - scn["group_budget_ils"]),
         "passport_needed_until": str(tools.passport_needed_until(scn, a["destination"]))} for a in alternatives]}
    known = re.sub(r"(?<=\d),(?=\d)", "", json.dumps(message))

    def problem(answer):
        text = answer.get("question_for_human") or ""
        if text.count("?") != 1:
            return "write exactly one question"
        # Guard against an invented price: every long number has to come from the message.
        unknown = [n for n in re.findall(r"\d{3,}", re.sub(r"(?<=\d),(?=\d)", "", text)) if n not in known]
        return f"these numbers are not in the message: {unknown}" if unknown else None

    return decide(message, problem)["question_for_human"]


def smaller_group_note(scn):
    """Facts only: the team does not say who should stay home."""
    parts = []
    for dest, prices in tools.smaller_group_options(scn).items():
        low, anyone = min(prices.values()), len(prices) == len(scn["travelers"])
        who = "one of the travelers, whoever it is" if anyone else "one of these travelers: " + ", ".join(i.capitalize() for i in prices)
        parts.append(f" There is also {CITY_NAMES.get(dest, dest)} without {who} (gives up everyone coming), from {low} ILS before activities. "
                     f"That leaves at most {scn['group_budget_ils'] - low} ILS of the group budget for all the activities and meals. "
                     "We did not plan it, because everyone has to come, and we do not suggest who would stay home.")
    return "".join(parts)


# ---------------------------------------------------------------- one scenario

def run(sid):
    scn, trace = tools.load_scenario(sid), Trace(OUTPUTS / f"trace_{sid}.json")
    plan_path = OUTPUTS / f"trip_plan_{sid}.json"
    plan_path.unlink(missing_ok=True)  # an old plan must not look like the result of this run
    (OUTPUTS / "for_noa" / f"{sid}.md").unlink(missing_ok=True)
    check = tools.destination_check(scn)
    possible = [d for d, r in check.items() if r["possible"]]
    text = " ".join(f"{d}: possible, at least {r['lowest_cost_without_activities']} ILS." if r["possible"]
                    else f"{d}: not possible ({'; '.join(p['reason'] for p in r['problems'])})." for d, r in check.items())
    trace.add("travel_agent", "propose", f"Starts {sid} and checks the destinations. {text}", 1, "team")

    if possible:
        options = tools.logistics_facts(scn)["options"]
        lowest = min(logistics_floor(scn, d, check[d]["lowest_cost_without_activities"]) for d in possible)
        meals = min(money_to_keep(scn, d, check[d]["lowest_cost_without_activities"]) for d in possible)
        frame = decide({"task": "budget_frame", "scenario": scn, "destinations": check, "options": options}, lambda a: frame_problem(scn, a, lowest, meals=meals))
        trace.add("travel_agent", "propose", f"Sets the budget frame before booking: {frame['logistics_max']} ILS for transport and lodging, {frame['activities_max']} ILS for activities. {frame['reason']}", 1, "team")
        approved, plan, vetoes = make_plan(scn, {k: int(frame[k]) for k in ("logistics_max", "activities_max")}, trace)
        result = {"scenario_id": sid, "status": "feasible", **plan} if approved else None
    else:
        violated, vetoes = violated_constraints(scn), []
        trace.add("travel_agent", "propose", "No destination can meet all the limits, so there is no valid plan. Looks for the smallest changes that make a trip possible.", 1, "team")
        alternatives, not_shown = plan_alternatives(scn, trace)
        result = None
        if alternatives:
            question = ask_noa(scn, alternatives, violated)
            if not_shown:
                question += " Also possible, but without a full plan here: " + " | ".join(not_shown)
            question += smaller_group_note(scn)
            trace.add("travel_agent", "escalate", question, 1, "noa")
            result = {"scenario_id": sid, "status": "infeasible", "violated_constraints": violated, "question_for_human": question, "alternatives": alternatives}

    if result is None:
        write(NEEDS_HUMAN / f"{sid}.json", {"scenario_id": sid, "message": "The team did not reach an approved plan. A human has to decide how to continue.", "open_vetoes": vetoes})
        return f"{sid}: STOPPED without an approved plan, see {NEEDS_HUMAN.name}/{sid}.json"

    # Last gate: the official checks. A plan that fails them is not saved.
    fails, warns = tools.official.check_trip_plan(tools.WORLD, scn, json.loads(json.dumps(result)))
    more_fails, more_warns = tools.official.check_trace(trace, scn, result["status"])
    if fails + more_fails:
        raise RuntimeError(f"{sid}: the official checks failed: {fails + more_fails}")
    write(plan_path, result)
    noa_page.write_page(scn, result, OUTPUTS)
    return f"{sid}: {result['status']}, {len(trace)} messages, {sum(e['action'] == 'veto' for e in trace)} veto(es), official checks passed. Warnings: {warns + more_warns}"


def safe_run(sid):
    try:
        return run(sid)
    except Exception:
        return f"{sid}: FAILED\n{traceback.format_exc()}"


if __name__ == "__main__":
    claude_bin()  # stop here if the CLI is missing, before any old result is replaced
    ids = sys.argv[1:] or ["s1", "s2", "s3", "s4"]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(safe_run, ids))
    print("\n" + "\n".join(results))
    sys.exit(any("official checks passed" not in r for r in results))
