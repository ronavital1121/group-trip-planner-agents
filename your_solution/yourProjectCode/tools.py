"""Code tools shared by the agents. No model is called here.

destination_check  which destinations can work at all, before planning starts
cost_calculator    cost for the group and per traveler, and the real cost of other options
rule_checker       every hard-rule violation in a proposal, as a list of vetoes

A "proposal" uses the fields of trip_plan.json. Costs come from the official validator,
so our numbers cannot drift away from the ones the submission is checked against.
"""
import copy
import datetime as dt
import re
import sys
from collections import Counter
from itertools import combinations, product
from pathlib import Path

# Windows may use an encoding without Hebrew for the output, and then a print would crash the run.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

REPO = Path(__file__).resolve().parents[2]
PACK = REPO / "instructions_and_data"
sys.path.insert(0, str(PACK / "selfValidationTool"))
sys.dont_write_bytecode = True
import validate as official  # noqa: E402

WORLD = official.World(str(PACK / "data"))
RULES = WORLD.rules
LOGISTICS, ITINERARY = "logistics", "itinerary"
LOGISTICS_COSTS = ("transport", "lodging", "documents", "local_transport")


def load_scenario(sid):
    return official.load(str(PACK / "scenarios" / f"{sid}.json"))


def trip_dates(scn):
    start, end = (official.d_of(scn["trip"][k]) for k in ("start_date", "end_date"))
    return [start + dt.timedelta(days=n) for n in range((end - start).days + 1)]


def hhmm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def passport_needed_until(scn, dest):
    rule, end = RULES["destinations"][dest]["passport"], trip_dates(scn)[-1]
    if not rule:
        return None
    return official.add_months(end, rule.get("min_validity_months_after_departure", 0))


def fixed_start(activity):
    """Some activities leave once a day. The data says so only in the Hebrew note."""
    m = re.search(r"יציאה אחת ביום, (\d\d:\d\d)", activity.get("notes") or "")
    return m.group(1) if m else None


def opening(activity, date):
    """(open, close) on that date, or None if closed."""
    day = official.dow(date)
    return official.hours_for(activity, day) if day in activity["days"] else None


def time_limits(t, dest):
    """Earliest activity start after an outbound trip, or latest activity end before a return."""
    transfer = RULES["destinations"][dest]["transfer_min"]
    if t["direction"] == "outbound":
        return official.tmin(t["arrive"]) + transfer
    key = "flight_checkin_buffer_min" if t["mode"] == "flight" else "bus_buffer_min"
    return official.tmin(t["depart"]) - RULES["timing"][key] - transfer


# ---------------------------------------------------------------- cost_calculator

def cost_calculator(scn, plan):
    """{'total', 'by_category', 'per_traveler'} or None if the destination is unknown."""
    p = copy.deepcopy(plan)
    official.compute(WORLD, scn, p, [])
    return p.get("_computed")


def budget_status(scn, plan):
    """The cost plus what it breaks: the group budget and the personal caps."""
    c = cost_calculator(scn, plan)
    caps = {t["id"]: t["personal_budget_ils"] for t in scn["travelers"] if t["personal_budget_ils"] is not None}
    return {
        "total": c["total"],
        "within_group_budget": c["total"] <= scn["group_budget_ils"],
        "capped_travelers": {i: {"cost": c["per_traveler"][i], "cap": cap, "within_cap": c["per_traveler"][i] <= cap}
                             for i, cap in caps.items() if i in c["per_traveler"]},
        "per_traveler": c["per_traveler"],
    }


def transport_options(scn, plan):
    """What the same plan costs if everyone takes each possible outbound + return pair."""
    dates, dest = trip_dates(scn), plan["destination"]
    ids = plan.get("traveler_ids") or [t["id"] for t in scn["travelers"]]
    now = cost_calculator(scn, plan)["total"]

    def running(direction, date):
        return [t for t in WORLD.transport.values()
                if t["city"] == dest and t["direction"] == direction and official.dow(date) in t["days"]]

    rows = []
    for out, ret in product(running("outbound", dates[0]), running("return", dates[-1])):
        p = dict(plan, transport=[{"transport_id": out["id"], "date": str(dates[0]), "traveler_ids": ids},
                                  {"transport_id": ret["id"], "date": str(dates[-1]), "traveler_ids": ids}])
        s = budget_status(scn, p)
        rows.append({"outbound": out["id"], "return": ret["id"], "price_per_person": out["price_pp"] + ret["price_pp"],
                     "group_total": s["total"], "change_in_group_total": s["total"] - now,
                     "within_group_budget": s["within_group_budget"], "capped_travelers": s["capped_travelers"],
                     "first_day_activities_from": hhmm(time_limits(out, dest)),
                     "last_day_activities_until": hhmm(time_limits(ret, dest))})
    return rows


def room_swaps(scn, plan, relaxes=()):
    """What happens if two travelers in different rooms trade places. Only valid swaps are 'ok'."""
    steps = {t["id"]: t["max_steps"] for t in scn["travelers"]}
    place = {}
    for lo in plan.get("lodging", []):
        for r in lo.get("rooms", []):
            for i in r.get("traveler_ids", []):
                place[i] = (lo["hotel_id"], r["room_type"], [x for x in r["traveler_ids"] if x != i])
    rows = []
    for a, b in combinations(place, 2):
        if b in place[a][2]:
            continue
        p = copy.deepcopy(plan)
        for lo in p["lodging"]:
            for r in lo["rooms"]:
                r["traveler_ids"] = [{a: b, b: a}.get(i, i) for i in r["traveler_ids"]]
        s = budget_status(scn, p)
        too_many = [i for i, (h, *_) in ((a, place[b]), (b, place[a]))
                    if steps.get(i) is not None and h in WORLD.hotels and WORLD.hotels[h]["steps"] > steps[i]]
        over = [i for i, c in s["capped_travelers"].items() if not c["within_cap"]]
        rows.append({"swap": [a, b],
                     "result": {a: f"{place[b][1]} room in {place[b][0]}", b: f"{place[a][1]} room in {place[a][0]}"},
                     "cost": {i: s["per_traveler"][i] for i in (a, b)}, "over_cap": over, "too_many_steps_for": too_many,
                     "group_total": s["total"], "ok": (s["within_group_budget"] or "budget" in relaxes) and not over and not too_many})
    return rows


def _all_arrangements(scn, dest, traveler_ids=None):
    """Every way to divide everyone into rooms and hotels, within the step limits: [(hotel, people, price for the stay)]."""
    people = {t["id"]: t for t in scn["travelers"] if not traveler_ids or t["id"] in traveler_ids}
    nights, hotels = len(trip_dates(scn)) - 1, [h for h in WORLD.hotels.values() if h["city"] == dest]
    for groups in _room_groups(list(people)):
        fits = [[h for h in hotels if all(people[i]["max_steps"] is None or h["steps"] <= people[i]["max_steps"] for i in g)] for g in groups]
        for chosen in product(*fits):
            yield [(h["id"], tuple(g), h["room_price_per_night"]["single" if len(g) == 1 else "double"] * nights) for h, g in zip(chosen, groups)]


def room_arrangements(scn, dest, traveler_ids=None, company=False, calm=False):
    """For every set of hotels, with and without a quiet hotel for Noa: the cheapest way to divide everyone into rooms.

    room_swaps only trades places between two people. This also changes who is alone and how many rooms each hotel has.
    Equal prices are all kept, so that the closest one to a plan can be shown.
    company: only arrangements where nobody is the only one of the group in a hotel.
    calm: only arrangements where Noa is not in a hotel whose notes say it is noisy.
    """
    best = {}
    for rooms in _all_arrangements(scn, dest, traveler_ids):
        if company and 1 in Counter(h for h, g, _ in rooms for _ in g).values():
            continue
        if calm and any("noa" in g and noisy(h) for h, g, _ in rooms):
            continue
        key = (tuple(sorted({h for h, _, _ in rooms})), any("noa" in g and WORLD.hotels[h]["quiet"] for h, g, _ in rooms))
        total = sum(r[2] for r in rooms)
        if key not in best or total < best[key][0]:
            best[key] = (total, [rooms])
        elif total == best[key][0]:
            best[key][1].append(rooms)
    return best


def _describe_rooms(rooms):
    return [f"{h} {'single' if len(g) == 1 else 'double'}: {', '.join(g)}" for h, g, _ in rooms]


def rooms_table(scn, dest, traveler_ids=None, company=False, calm=False):
    """room_arrangements for the agents, from the cheapest."""
    return [{"hotels": list(used), "noa_in_a_quiet_hotel": quiet, "lodging_for_everyone": total, "example": _describe_rooms(ways[0]),
             "other_ways_at_the_same_price": len(ways) - 1}
            for (used, quiet), (total, ways) in sorted(room_arrangements(scn, dest, traveler_ids, company, calm).items(), key=lambda x: x[1][0])]


def cheaper_rooms(scn, plan, relaxes=()):
    """A cheaper way to divide the rooms in the same hotels, within all the limits and without giving up a quiet hotel for Noa. None if there is none."""
    now, place, mates = cost_calculator(scn, plan), {}, {}
    for lo in plan.get("lodging", []):
        for r in lo.get("rooms", []):
            for i in r.get("traveler_ids", []):
                place[i], mates[i] = lo["hotel_id"], set(r["traveler_ids"])
    ids = list(place)
    if not now or any(h not in WORLD.hotels for h in place.values()) or len({lo["hotel_id"] for lo in plan["lodging"]}) != len(plan["lodging"]):
        return None
    quiet = "noa" in place and WORLD.hotels[place["noa"]]["quiet"]
    found = []
    for (_, has_quiet), (total, ways) in ((k, v) for k, v in room_arrangements(scn, plan["destination"], ids).items() if set(k[0]) <= set(place.values())):
        if total >= now["by_category"]["lodging"] or (quiet and not has_quiet):
            continue
        for rooms in ways:
            p = dict(plan, lodging=[{**lo, "rooms": [{"room_type": "single" if len(g) == 1 else "double", "traveler_ids": list(g)} for h, g, _ in rooms if h == lo["hotel_id"]]}
                                    for lo in plan["lodging"] if any(h == lo["hotel_id"] for h, _, _ in rooms)])
            s = budget_status(scn, p)
            if any(not c["within_cap"] for c in s["capped_travelers"].values()) or not (s["within_group_budget"] or "budget" in relaxes):
                continue
            moved = [i for h, g, _ in rooms for i in g if place[i] != h]
            new_mates = sum(mates[i] != set(g) for _, g, _ in rooms for i in g)
            found.append(((total, len(moved), new_mates), rooms, moved, s))
    if not found:
        return None
    _, rooms, moved, s = min(found, key=lambda x: x[0])
    return {"rooms": _describe_rooms(rooms), "group_saves": now["total"] - s["total"], "moves_to_another_hotel": moved,
            "change_in_cost": {i: c - now["per_traveler"][i] for i, c in s["per_traveler"].items() if c != now["per_traveler"][i]}}


def noisy(hotel_id):
    """The data has no 'noisy' field, only notes such as "רועש" (noisy)."""
    return "רועש" in WORLD.hotels.get(hotel_id, {}).get("notes", "")


def noa_out_of_a_noisy_hotel(scn, plan, relaxes=()):
    """If Noa is in a hotel whose notes say it is noisy: the cheapest division, within all the limits, that puts her in a hotel
    that is quiet or at least not noted as noisy. None if she is not in a noisy hotel or there is no such division."""
    now, ids = cost_calculator(scn, plan), plan.get("traveler_ids") or [t["id"] for t in scn["travelers"]]
    noa_hotel = next((lo["hotel_id"] for lo in plan.get("lodging", []) for r in lo.get("rooms", []) if "noa" in r.get("traveler_ids", [])), None)
    if not now or not noa_hotel or not noisy(noa_hotel):
        return None
    found = []
    for rooms in _all_arrangements(scn, plan["destination"], ids):
        noa_now = next(h for h, g, _ in rooms if "noa" in g)
        if noisy(noa_now):
            continue
        hotels = sorted({h for h, _, _ in rooms})
        p = dict(plan, lodging=[{"hotel_id": h, "check_in": plan["lodging"][0].get("check_in"), "check_out": plan["lodging"][0].get("check_out"),
                                 "rooms": [{"room_type": "single" if len(g) == 1 else "double", "traveler_ids": list(g)} for x, g, _ in rooms if x == h]}
                                for h in hotels])
        s = budget_status(scn, p)
        if any(not c["within_cap"] for c in s["capped_travelers"].values()) or not (s["within_group_budget"] or "budget" in relaxes):
            continue
        found.append((sum(r[2] for r in rooms), rooms, noa_now, s))
    if not found:
        return None
    lodging, rooms, noa_now, s = min(found, key=lambda x: x[0])
    return {"noa_now_in": noa_hotel, "notes_of_her_hotel": WORLD.hotels[noa_hotel]["notes"], "noa_would_be_in": noa_now,
            "notes_of_that_hotel": WORLD.hotels[noa_now]["notes"], "rooms": _describe_rooms(rooms),
            "lodging_now": now["by_category"]["lodging"], "lodging_then": lodging, "group_pays_more": s["total"] - now["total"]}


def upgrades(scn, plan, relaxes=()):
    """What the money that is left after the activities could improve: {'left_of_group_budget', 'transport', 'lodging'}, or None.

    The activities stay in the plan, and every option here meets all the limits, with the personal caps.
    transport: pairs that give more usable time on the first or last day, and less on neither.
    lodging: for each set of hotels, the cheapest division where nobody gets a hotel with fewer stars and someone gets a better one,
    Noa does not lose a quiet hotel, and no more travelers are alone in a hotel.
    cheaper_division_of_the_same_hotels: what Noa has to be told if that option is taken, or None.
    Every option also leaves enough money for the meals that are not planned, and left_of_group_budget is what is free after them.
    None if nothing is free, or if the money may be needed for a new passport, whose price is not in the data.
    """
    now = cost_calculator(scn, plan)
    if "budget" in relaxes or "passport" in relaxes or not now:
        return None
    meals = meal_money(scn, plan, relaxes)
    free = meals["left_of_group_budget"] - (meals["estimate_for_everyone"] if meals["keep"] else 0)
    if free <= 0:
        return None
    allowed = lambda p: not rule_checker(scn, p, None, "full", relaxes) and not meal_vetoes(scn, p, "full", relaxes)
    ids, dates, stars = list(now["per_traveler"]), trip_dates(scn), lambda h: WORLD.hotels[h]["stars"]

    def row(p, **extra):
        c = cost_calculator(scn, p)
        return {**extra, "group_pays_more": c["total"] - now["total"],
                "change_in_cost": {i: c["per_traveler"][i] - now["per_traveler"][i] for i in ids if c["per_traveler"][i] != now["per_traveler"][i]}}

    legs = {WORLD.transport[t["transport_id"]]["direction"]: t["transport_id"] for t in plan["transport"]}
    options = {(o["outbound"], o["return"]): o for o in transport_options(scn, plan)}
    mine, transport = options.get((legs["outbound"], legs["return"])), []
    for (out, ret), o in options.items():
        gains = mine and (o["first_day_activities_from"] <= mine["first_day_activities_from"] and o["last_day_activities_until"] >= mine["last_day_activities_until"]
                          and (o["first_day_activities_from"], o["last_day_activities_until"]) != (mine["first_day_activities_from"], mine["last_day_activities_until"]))
        p = dict(plan, transport=[{"transport_id": out, "date": str(dates[0]), "traveler_ids": ids}, {"transport_id": ret, "date": str(dates[-1]), "traveler_ids": ids}])
        if gains and allowed(p):
            transport.append(row(p, outbound=out, **{"return": ret}, first_day_activities_from=o["first_day_activities_from"], last_day_activities_until=o["last_day_activities_until"]))

    place = {i: lo["hotel_id"] for lo in plan["lodging"] for r in lo["rooms"] for i in r["traveler_ids"]}
    alone = lambda where: sum(n == 1 for n in Counter(where.values()).values())
    best = {}
    for rooms in _all_arrangements(scn, plan["destination"], ids):
        then = {i: h for h, g, _ in rooms for i in g}
        if any(stars(then[i]) < stars(place[i]) for i in ids) or all(stars(then[i]) == stars(place[i]) for i in ids) or alone(then) > alone(place):
            continue
        if "noa" in ids and WORLD.hotels[place["noa"]]["quiet"] and not WORLD.hotels[then["noa"]]["quiet"]:
            continue
        key, total = tuple(sorted(set(then.values()))), sum(x[2] for x in rooms)
        if key in best and best[key][0] <= total:
            continue
        p = dict(plan, lodging=[{"hotel_id": h, "check_in": str(dates[0]), "check_out": str(dates[-1]),
                                 "rooms": [{"room_type": "single" if len(g) == 1 else "double", "traveler_ids": list(g)} for x, g, _ in rooms if x == h]} for h in key])
        if allowed(p):
            best[key] = (total, row(p, hotels=list(key), rooms=_describe_rooms(rooms), everyone_in_one_hotel=len(key) == 1,
                                   cheaper_division_of_the_same_hotels=cheaper_rooms(scn, p, relaxes)))
    if not transport and not best:
        return None
    by_price = lambda rows: sorted(rows, key=lambda x: x["group_pays_more"])
    return {"left_of_group_budget": free, "transport": by_price(transport), "lodging": by_price(v for _, v in best.values())}


# ---------------------------------------------------------------- money for the meals

MIN_ACTIVITIES_PP = 100  # if the meals leave less than this for activities, they cannot all be paid from the budget


def main_meals(scn, dest, traveler_ids=None, transport=()):
    """Lunches and dinners of each traveler during the trip, and what one costs: {id: {'meals', 'price_of_one'}}.

    The price is the cheapest restaurant in the destination that suits the traveler. Breakfast is included in every hotel.
    Without transport, every lunch and dinner is counted, except dinner on the last day.
    """
    days = len(trip_dates(scn))
    out = {}
    for t in scn["travelers"]:
        if traveler_ids and t["id"] not in traveler_ids:
            continue
        meals = 2 * days - 1
        for leg in transport:
            if t["id"] in leg["traveler_ids"]:
                x = WORLD.transport[leg["transport_id"]]
                limit = time_limits(x, dest)
                if x["direction"] == "outbound":
                    meals -= limit > 14 * 60  # too late for lunch on the first day
                else:
                    meals -= limit < 13 * 60  # too early for lunch on the last day
        prices = [a["price_pp"] for a in WORLD.acts.values() if a["city"] == dest and a["category"] == "food"
                  and (t["dietary"] != "vegetarian" or a["vegetarian_ok"]) and (t["max_steps"] is None or a["steps"] <= t["max_steps"])]
        out[t["id"]] = {"meals": meals, "price_of_one": min(prices)}
    return out


def meal_money(scn, plan, relaxes=()):
    """The meals that are not in the plan, about what they cost, and if the money that is left can pay for them.

    keep is False if even the cheapest trip to this destination cannot pay for all the meals, or if Noa might go over the budget.
    Then nothing is required, and Noa is only told the numbers.
    """
    dest, cost = plan["destination"], cost_calculator(scn, plan)
    ids = list(cost["per_traveler"])
    meals, planned = main_meals(scn, dest, ids, plan["transport"]), Counter()
    for day in plan.get("days", []):
        for it in day["items"]:
            if WORLD.acts[it["activity_id"]]["category"] == "food":
                planned.update(it["traveler_ids"])
    missing = {i: max(0, m["meals"] - planned[i]) for i, m in meals.items()}
    estimate = {i: missing[i] * meals[i]["price_of_one"] for i in ids}
    everything = {i: m["meals"] * m["price_of_one"] for i, m in main_meals(scn, dest, ids).items()}
    lowest = destination_check(scn, ids, relaxes)[dest]["lowest_cost_without_activities"]
    caps = {t["id"]: t["personal_budget_ils"] for t in scn["travelers"] if t["id"] in ids and t["personal_budget_ils"] is not None}
    return {"planned": {i: planned[i] for i in ids}, "missing": missing, "estimate": estimate, "estimate_for_everyone": sum(estimate.values()),
            "every_lunch_and_dinner_of_the_trip": sum(everything.values()),
            "left_of_group_budget": scn["group_budget_ils"] - cost["total"],
            "left_of_personal_cap": {i: cap - cost["per_traveler"][i] for i, cap in caps.items()},
            "keep": "budget" not in relaxes and lowest + sum(everything.values()) + MIN_ACTIVITIES_PP * len(ids) <= scn["group_budget_ils"]
            and all(lowest / len(ids) + everything[i] + MIN_ACTIVITIES_PP <= cap for i, cap in caps.items())}


def meal_vetoes(scn, plan, stage="full", relaxes=()):
    """Vetoes if the plan spends the money that the travelers need for the meals that are not planned."""
    m = meal_money(scn, dict(plan, days=[]) if stage == "logistics" else plan, relaxes)
    if not m["keep"]:
        return []
    owner = LOGISTICS if stage == "logistics" else ITINERARY
    spare = MIN_ACTIVITIES_PP if stage == "logistics" else 0
    also = f", and at least {spare} ILS per traveler is needed for activities" if spare else ""
    out = []
    need = m["estimate_for_everyone"] + spare * len(m["missing"])
    if m["left_of_group_budget"] < need:
        out.append({"rule": "meal_money", "item_id": None, "traveler_id": None, "return_to": owner,
                    "reason": f"{m['left_of_group_budget']:g} ILS of the group budget is left, but the lunches and dinners that are not planned cost about {m['estimate_for_everyone']} ILS for the group{also}. Spend at least {need - m['left_of_group_budget']:g} ILS less"})
    for i, left in m["left_of_personal_cap"].items():
        if left < m["estimate"][i] + spare:
            out.append({"rule": "meal_money", "item_id": None, "traveler_id": i, "return_to": owner,
                        "reason": f"{i} has {left:g} ILS left under the personal cap, but the lunches and dinners that are not planned cost {i} about {m['estimate'][i]} ILS{also}. {i} has to spend at least {m['estimate'][i] + spare - left:g} ILS less"})
    return out


# ---------------------------------------------------------------- destination_check

def _cheapest_rooms(people, hotels, steps):
    """Lowest price per night for everyone, trying every way to share rooms."""
    if not people:
        return 0

    def price(kind, who):
        fits = [h["room_price_per_night"][kind] for h in hotels
                if all(steps[i] is None or h["steps"] <= steps[i] for i in who)]
        return min(fits, default=float("inf"))

    first, rest = people[0], people[1:]
    best = price("single", [first]) + _cheapest_rooms(rest, hotels, steps)
    for other in rest:
        left = [i for i in rest if i != other]
        best = min(best, price("double", [first, other]) + _cheapest_rooms(left, hotels, steps))
    return best


def destination_check(scn, traveler_ids=None, relaxes=()):
    """For each destination: is it possible, and what is the lowest cost without any activity."""
    dates, people = trip_dates(scn), [t for t in scn["travelers"] if not traveler_ids or t["id"] in traveler_ids]
    nights, steps = len(dates) - 1, {t["id"]: t["max_steps"] for t in people}
    out = {}
    for dest in scn["destinations_allowed"]:
        info, problems = RULES["destinations"][dest], []
        need = passport_needed_until(scn, dest)
        short = [t["id"] for t in people if need and official.d_of(t["passport_expires"]) < need]
        if short and "passport" not in relaxes:
            problems.append({"rule": "passport", "traveler_ids": short, "reason": f"passport must be valid until {need}"})
        if scn.get("abroad_only") and not info["abroad"] and "abroad_only" not in relaxes:
            problems.append({"rule": "abroad_only", "reason": "the destination is not abroad"})
        fare = 0
        for direction, date in (("outbound", dates[0]), ("return", dates[-1])):
            fare += min((t["price_pp"] for t in WORLD.transport.values() if t["city"] == dest
                         and t["direction"] == direction and official.dow(date) in t["days"]), default=float("inf"))
        each = fare + info["local_transport_pp_per_day"] * len(dates) + sum(
            RULES["documents"][d]["fee_pp_ils"] for d in info["documents"])
        hotels = [h for h in WORLD.hotels.values() if h["city"] == dest]
        capped = {}
        low = len(people) * each + nights * _cheapest_rooms(list(steps), hotels, steps)
        if low > scn["group_budget_ils"] and "budget" not in relaxes:
            problems.append({"rule": "budget", "reason": f"the lowest possible cost is {low}, the group budget is {scn['group_budget_ils']}"})
        for t in people:
            fits = [h for h in hotels if t["max_steps"] is None or h["steps"] <= t["max_steps"]]
            own = each + nights * min((min(h["room_price_per_night"]["single"], h["room_price_per_night"]["double"] / 2)
                                       for h in fits), default=float("inf"))
            cap = t["personal_budget_ils"]
            if cap is not None:
                capped[t["id"]] = {"cap": cap, "lowest_cost_without_activities": own}
            if cap is not None and own > cap and "budget" not in relaxes:
                problems.append({"rule": "personal_budget", "traveler_ids": [t["id"]], "reason": f"the lowest possible cost is {own:g}, the cap is {cap}"})
        out[dest] = {"possible": not problems, "problems": problems, "abroad": info["abroad"],
                     "passport_needed_until": str(need) if need else None, "lowest_cost_without_activities": low,
                     "personal_caps": capped}
    return out


def _room_groups(people):
    """Every way to share single and double rooms."""
    if not people:
        yield []
        return
    first, rest = people[0], people[1:]
    for groups in _room_groups(rest):
        yield [[first]] + groups
    for other in rest:
        for groups in _room_groups([i for i in rest if i != other]):
            yield [[first, other]] + groups


def destination_comparison(scn, traveler_ids=None, relaxes=()):
    """The same standard for every possible destination, so that none of them is described unfairly.

    For each one: the cheapest arrangement with the longest stay, and with Noa in a quiet hotel if there is one.
    The group may be split between hotels, so a hotel that one traveler cannot use is not a reason against the city.
    """
    dates = trip_dates(scn)
    nights = len(dates) - 1
    people = {t["id"]: t for t in scn["travelers"] if not traveler_ids or t["id"] in traveler_ids}
    out = {}
    for dest, result in destination_check(scn, traveler_ids, relaxes).items():
        if not result["possible"]:
            continue
        info = RULES["destinations"][dest]
        extra = info["local_transport_pp_per_day"] * len(dates) + sum(RULES["documents"][d]["fee_pp_ils"] for d in info["documents"])
        legs = [[t for t in WORLD.transport.values() if t["city"] == dest and t["direction"] == direction and official.dow(date) in t["days"]]
                for direction, date in (("outbound", dates[0]), ("return", dates[-1]))]
        hotels = [h for h in WORLD.hotels.values() if h["city"] == dest]
        best = None
        for groups in _room_groups(list(people)):
            fits = [[(h, g) for h in hotels if all(people[i]["max_steps"] is None or h["steps"] <= people[i]["max_steps"] for i in g)] for g in groups]
            for rooms in product(*fits):
                price = {id(g): h["room_price_per_night"]["single" if len(g) == 1 else "double"] * nights for h, g in rooms}
                quiet = any("noa" in g and h["quiet"] for h, g in rooms)
                for o, r in product(*legs):
                    each = extra + o["price_pp"] + r["price_pp"]
                    per = {i: each + price[id(g)] / len(g) for _, g in rooms for i in g}
                    total = sum(per.values())
                    over_cap = any(t["personal_budget_ils"] is not None and per[i] > t["personal_budget_ils"] for i, t in people.items())
                    if "budget" not in relaxes and (total > scn["group_budget_ils"] or over_cap):
                        continue
                    score = (not quiet, time_limits(o, dest) - time_limits(r, dest), total)
                    if best is None or score < best[0]:
                        best = (score, total, per, rooms, o, r, quiet)
        _, total, per, rooms, o, r, quiet = best
        acts = [a for a in WORLD.acts.values() if a["city"] == dest]
        out[dest] = {
            "abroad": info["abroad"], "lowest_cost_without_activities": result["lowest_cost_without_activities"],
            "fair_example": {
                "cost_without_activities": int(total), "left_of_group_budget": int(scn["group_budget_ils"] - total),
                "left_of_personal_budget": {i: int(t["personal_budget_ils"] - per[i]) for i, t in people.items() if t["personal_budget_ils"] is not None},
                "noa_in_a_quiet_hotel": quiet, "group_split_between_hotels": len({h["id"] for h, _ in rooms}) > 1,
                "rooms": [f"{h['id']} {'single' if len(g) == 1 else 'double'}: {', '.join(g)}" for h, g in rooms],
                "transport": f"{o['id']} + {r['id']}",
                "first_day_activities_from": hhmm(time_limits(o, dest)), "last_day_activities_until": hhmm(time_limits(r, dest))},
            "activities_by_wish": {"nature": sum(a["category"] == "nature" for a in acts), "quiet": sum(bool(a["quiet"]) for a in acts),
                                   "nightlife": sum(a["category"] == "nightlife" for a in acts)}}
    return out


def fair_logistics_cost(scn, dest, traveler_ids=None, relaxes=()):
    """The price of the fair_example, but with nobody alone in a hotel and Noa not in a noisy one, if that is possible.

    A budget frame below this would force Logistics to lose hours of the trip or to leave someone alone.
    """
    example = destination_comparison(scn, traveler_ids, relaxes)[dest]["fair_example"]
    per_person = logistics_facts(scn, traveler_ids, relaxes)["options"][dest]
    people = [t["id"] for t in scn["travelers"] if not traveler_ids or t["id"] in traveler_ids]
    outbound, back = example["transport"].split(" + ")
    travel = (WORLD.transport[outbound]["price_pp"] + WORLD.transport[back]["price_pp"] + per_person["documents_and_local_transport_per_person"]) * len(people)
    rooms = [total for (_, quiet), (total, _) in room_arrangements(scn, dest, traveler_ids, company=True, calm=True).items() if quiet == example["noa_in_a_quiet_hotel"]]
    return travel + min(rooms) if rooms else example["cost_without_activities"]


def money_notes(scn, plan, relaxes=()):
    """What every plan tells Noa about money, written by code so that it is always there and always right."""
    cost, dest, budget = cost_calculator(scn, plan), plan["destination"], scn["group_budget_ils"]
    ids, total, m = list(cost["per_traveler"]), cost["total"], meal_money(scn, plan, relaxes)
    extra = m["estimate_for_everyone"]
    if total <= budget:
        issue = f"{budget - total} ILS of the group budget is not used."
        decision = f"The plan costs {total} ILS out of {budget} ILS."
        reason = "The team does not add spending only to use up the budget. "
        if not extra:
            reason += "Noa can keep this money or add to the plan."
        elif extra <= budget - total:
            reason += f"About {extra} ILS of it is needed for the meals that are not planned. Noa can keep the rest or add to the plan."
        else:
            reason += f"The meals that are not planned cost about {extra} ILS, which is more than this."
    else:
        low = destination_check(scn, ids, relaxes)[dest]["lowest_cost_without_activities"]
        issue = f"The plan is {total - budget} ILS over the group budget."
        decision = f"The plan costs {total} ILS. The group budget is {budget} ILS."
        reason = (f"The cheapest possible trip to {dest}, with no activities at all, costs {low} ILS, so at least {low - budget} ILS over the budget cannot be avoided. "
                  f"The other {total - low} ILS is the team's choice of flights, rooms and activities, and can be reduced.")
    notes = [{"traveler_id": "noa", "issue": issue, "decision": decision, "reason": reason}]
    per = sorted(cost["per_traveler"].items(), key=lambda x: -x[1])
    notes.append({"traveler_id": "noa", "issue": "The plan does not cost the same for every traveler.",
                  "decision": "Cost of each traveler: " + ", ".join(f"{i} {c:g} ILS" for i, c in per) + ".",
                  "reason": "This is transport, an equal share of the room, documents, local transport and the activities each one joins. How to share the cost is Noa's decision."})
    planned = "Planned restaurant meals in the whole trip: " + ", ".join(f"{i} {n}" for i, n in m["planned"].items()) + "."
    if not extra:
        notes.append({"traveler_id": "noa", "issue": "Every lunch and dinner is planned.", "decision": planned, "reason": "Breakfast is included in the hotel."})
        return notes
    reason = (f"Breakfast is included in the hotel. The other lunches and dinners are an extra cost of about {extra} ILS for the group, at the price of the cheapest restaurant that suits each traveler: "
              + ", ".join(f"{i} {n} meals, about {m['estimate'][i]} ILS" for i, n in m["missing"].items() if n) + ".")
    if total <= budget:
        reason += " The group budget that is left covers this." if extra <= budget - total else f" The group budget that is left is {budget - total} ILS, so about {extra - budget + total} ILS is missing."
    for i, left in m["left_of_personal_cap"].items():
        reason += f" {i} has {left:g} ILS left under the personal limit, which " + ("covers these meals." if m["estimate"][i] <= left else "does not cover these meals.")
    notes.append({"traveler_id": "noa", "issue": "The total does not include every meal.", "decision": planned, "reason": reason})
    return notes


def same_price_sharing(scn, plan, relaxes=()):
    """Other ways to choose who shares with whom, in the same hotels and for the same group price, when Noa's place does not change."""
    now, place, mates = cost_calculator(scn, plan), {}, {}
    for lo in plan["lodging"]:
        for r in lo["rooms"]:
            for i in r["traveler_ids"]:
                place[i], mates[i] = lo["hotel_id"], set(r["traveler_ids"])
    pairs = lambda groups: frozenset(frozenset(g) for g in groups if len(g) > 1)
    current, found = pairs(mates.values()), {}
    for rooms in _all_arrangements(scn, plan["destination"], list(place)):
        hotel = {i: h for h, g, _ in rooms for i in g}
        groups = [g for _, g, _ in rooms]
        if set(hotel.values()) != set(place.values()) or sum(r[2] for r in rooms) != now["by_category"]["lodging"]:
            continue
        noa_moves = "noa" in place and (hotel["noa"] != place["noa"] or not any("noa" in g and len(g) == len(mates["noa"]) for g in groups))
        if pairs(groups) == current or noa_moves:
            continue
        p = dict(plan, lodging=[{**lo, "rooms": [{"room_type": "single" if len(g) == 1 else "double", "traveler_ids": list(g)} for h, g, _ in rooms if h == lo["hotel_id"]]}
                                for lo in plan["lodging"]])
        if rule_checker(scn, p, None, "full", relaxes):
            continue
        per = cost_calculator(scn, p)["per_traveler"]
        row = {"pairs": sorted(sorted(g) for g in groups if len(g) > 1), "moves": {i: hotel[i] for i in place if hotel[i] != place[i]},
               "change_in_cost": {i: per[i] - now["per_traveler"][i] for i in per if per[i] != now["per_traveler"][i]}}
        key = pairs(groups)
        if key not in found or len(row["moves"]) < len(found[key]["moves"]):
            found[key] = row
    return sorted(found.values(), key=lambda r: (len(r["change_in_cost"]), len(r["moves"]), r["pairs"]))


def vegetarian_gap(scn, plan):
    """The time around a full day when no restaurant in the data is open for the vegetarians: (who, closed from, open again), or None."""
    who = [t["id"] for t in scn["travelers"] if t["id"] in plan["traveler_ids"] and t["dietary"] == "vegetarian"]
    places = [a for a in WORLD.acts.values() if a["city"] == plan["destination"] and a["category"] == "food" and a["vegetarian_ok"]]
    hours = {d: [h for h in (opening(a, d) for a in places) if h] for d in trip_dates(scn)}
    days = list(hours)
    closed = [n for n, d in enumerate(days) if not hours[d]]
    if not who or not closed or closed[0] == 0 or closed[-1] == len(days) - 1 or len(closed) != closed[-1] - closed[0] + 1:
        return None
    before, after = days[closed[0] - 1], days[closed[-1] + 1]
    return who, (before, max(h[1] for h in hours[before])), (after, min(h[0] for h in hours[after]))


TOGETHER_QUESTION = "Is it fine for you to sleep apart from the group, or should everyone stay in your quiet hotel?"


def together_note(scn, plan, relaxes=()):
    """If Noa sleeps in a quiet hotel apart from everyone: the price of moving the same rooms to that hotel, if every limit still holds. Or None."""
    mine = next((lo for lo in plan["lodging"] if any("noa" in r["traveler_ids"] for r in lo["rooms"])), None)
    if not mine or len(plan["lodging"]) == 1 or any(len(r["traveler_ids"]) > 1 for r in mine["rooms"]) or not WORLD.hotels[mine["hotel_id"]]["quiet"]:
        return None
    together = {**plan, "lodging": [{**mine, "rooms": [r for lo in plan["lodging"] for r in lo["rooms"]]}]}
    if rule_checker(scn, together, relaxes=relaxes):
        return None
    now, then = cost_calculator(scn, plan), cost_calculator(scn, together)
    change = {i: then["per_traveler"][i] - now["per_traveler"][i] for i in plan["traveler_ids"]}
    each = ", ".join(f"{i} {abs(c):g} ILS {'more' if c > 0 else 'less'}" if c else f"{i} the same" for i, c in change.items())
    extra = then["total"] - now["total"]
    left = " and ".join(lo["hotel_id"] for lo in plan["lodging"] if lo is not mine)
    night = [t["id"] for t in scn["travelers"] if t["id"] in change and "חיי לילה" in t["wishes"]]
    give_up = f"The others would give up {left}" + (f", and {' and '.join(night)}, who wants nightlife, would sleep in a quiet hotel." if night else ".")
    return {"traveler_id": "noa", "issue": TOGETHER_QUESTION,
            "decision": f"In this plan Noa sleeps in {mine['hotel_id']}, apart from everyone else. All {len(change)} travelers can stay in {mine['hotel_id']} together instead, in the same rooms, "
                        f"for {abs(extra):g} ILS {'more' if extra >= 0 else 'less'} in total ({then['total']} ILS), and the plan still meets all the limits.",
            "reason": f"Each person would pay: {each}. {give_up} The data does not say if Noa minds sleeping apart, so this is Noa's choice."}


def other_notes(scn, plan, relaxes=()):
    """More things that code always tells Noa: who shares a room, the price of staying in one hotel, a long time with no vegetarian restaurant, and that a new passport is not in the price."""
    both = lambda groups: ", ".join(" with ".join(g) for g in groups)
    shared = sorted(sorted(r["traveler_ids"]) for lo in plan["lodging"] for r in lo["rooms"] if len(r["traveler_ids"]) > 1)
    notes = []
    if shared:
        ways = []
        for w in same_price_sharing(scn, plan, relaxes):
            changes = [f"{i} moves to {h}" for i, h in w["moves"].items()] + [f"{i} pays {abs(c):g} ILS {'more' if c > 0 else 'less'}" for i, c in w["change_in_cost"].items()]
            ways.append(both(w["pairs"]) + f" ({', '.join(changes) or 'nobody pays more'})")
        reason = "The data does not say who is comfortable sharing with whom, so please ask the travelers before booking."
        if ways:
            reason += " Other ways to share for the same group price, in the same hotels and with Noa's place unchanged: " + "; ".join(ways) + "."
        notes.append({"traveler_id": "noa", "issue": "Nobody was asked who they want to share a room with.", "decision": f"In this plan these travelers share: {both(shared)}.", "reason": reason})
    together = together_note(scn, plan, relaxes)
    if together:
        notes.append(together)
    gap = vegetarian_gap(scn, plan)
    if gap:
        who, (closes, at), (opens, again) = gap
        notes.append({"traveler_id": "noa", "issue": f"No restaurant suits a vegetarian from {closes} at {at} until {opens} at {again}.",
                      "decision": f"Food for {', '.join(who)} in that time, including dinner on {closes}, has to be arranged before the trip.",
                      "reason": "In the data, every restaurant with vegetarian food is closed in that time. Hotel breakfast is included."})
    if "passport" in relaxes:
        needed = str(passport_needed_until(scn, plan["destination"]))
        who = [t["id"] for t in scn["travelers"] if t["id"] in plan["traveler_ids"] and t["passport_expires"] < needed]
        left = scn["group_budget_ils"] - cost_calculator(scn, plan)["total"]
        notes.append({"traveler_id": "noa", "issue": "The price of a new passport is not included.",
                      "decision": f"The total does not include the passport renewal of {', '.join(who)}.",
                      "reason": "The data has no price for it. " + (f"Only {left} ILS of the group budget is left, so check the price and decide who pays." if left >= 0 else "Check the price and decide who pays.")})
    return notes


def cap_is_possible(scn, dest, traveler_ids):
    return not any(p["rule"] == "personal_budget" for p in destination_check(scn, traveler_ids)[dest]["problems"])


def relaxation_options(scn):
    """For a scenario with no valid plan: the smallest changes that make each destination possible.

    Leaving a traveler out is offered only if a rule blocks that traveler personally (a passport),
    so the team never picks someone to leave behind just to save money.
    """
    everyone, options = [t["id"] for t in scn["travelers"]], []
    for dest, result in destination_check(scn).items():
        kinds = {p["rule"] for p in result["problems"]}
        blocked = sorted({i for p in result["problems"] if p["rule"] == "passport" for i in p["traveler_ids"]})
        choices = [(sorted({"personal_budget": "budget"}.get(k, k) for k in kinds), everyone)]
        if blocked:
            choices.append((sorted({"personal_budget": "budget"}.get(k, k) for k in kinds - {"passport"}) + ["everyone_travels"],
                            [i for i in everyone if i not in blocked]))
        for relaxes, ids in choices:
            check = destination_check(scn, ids, relaxes)[dest]
            if check["possible"]:
                options.append({"destination": dest, "relaxes": list(dict.fromkeys(relaxes)), "traveler_ids": ids, "left_out": [i for i in everyone if i not in ids],
                                "lowest_cost_without_activities": check["lowest_cost_without_activities"],
                                "passport_needed_until": check["passport_needed_until"], "blocked_by_passport": blocked,
                                "personal_caps": check["personal_caps"]})
    return options


def smaller_group_options(scn):
    """Destinations that fit all the other limits if one traveler stays home, and no rule blocks that traveler.

    The team does not plan these and does not suggest who stays home. Noa is only told that they exist.
    """
    everyone, shown = [t["id"] for t in scn["travelers"]], {(o["destination"], *o["left_out"]) for o in relaxation_options(scn)}
    out = {}
    for i in everyone:
        for dest, r in destination_check(scn, [x for x in everyone if x != i], ["everyone_travels"]).items():
            if r["possible"] and (dest, i) not in shown:
                out.setdefault(dest, {})[i] = r["lowest_cost_without_activities"]
    return out


# ---------------------------------------------------------------- rule_checker

def rule_checker(scn, plan, frame=None, stage="full", relaxes=()):
    """Every hard-rule violation. stage='logistics' ignores the days, which do not exist yet."""
    vetoes = []

    def veto(rule, reason, return_to, item_id=None, traveler_id=None):
        vetoes.append({"rule": rule, "item_id": item_id, "traveler_id": traveler_id, "reason": reason, "return_to": return_to})

    if stage == "logistics":
        plan = dict(plan, days=[])
    dest, dates = plan.get("destination"), trip_dates(scn)
    if dest not in RULES["destinations"] or dest not in scn["destinations_allowed"]:
        veto("grounding", f"destination {dest!r} does not exist in the data", LOGISTICS, dest)
        return vetoes
    info = RULES["destinations"][dest]
    start, end = dates[0], dates[-1]
    people = {t["id"]: t for t in scn["travelers"]}
    ids = plan.get("traveler_ids") or list(people)

    def known(who, item, owner):
        for i in who:
            if i not in ids:
                veto("grounding", f"{i!r} is not a traveler in this plan", owner, item, i)
        return [i for i in who if i in ids and i in people]

    for i in ids:
        if i not in people:
            veto("grounding", f"{i!r} is not a traveler in this scenario", LOGISTICS, None, i)
    ids = [i for i in ids if i in people]
    for i in people:
        if i not in ids and "everyone_travels" not in relaxes:
            veto("everyone_travels", f"{i} is missing from the plan", LOGISTICS, None, i)
    if scn.get("abroad_only") and not info["abroad"] and "abroad_only" not in relaxes:
        veto("abroad_only", "the scenario requires a destination abroad", LOGISTICS, dest)

    # passport and documents
    need = passport_needed_until(scn, dest)
    for i in ids:
        expires = official.d_of(people[i]["passport_expires"])
        if need and expires < need and "passport" not in relaxes:
            veto("passport", f"the passport expires on {expires} and must be valid until {need}", LOGISTICS, dest, i)
    have = {}
    for d in plan.get("documents", []):
        if d.get("doc_id") not in RULES["documents"]:
            veto("grounding", "this document does not exist in the data", LOGISTICS, d.get("doc_id"))
            continue
        have.setdefault(d["doc_id"], set()).update(known(d.get("traveler_ids", []), d["doc_id"], LOGISTICS))
    for doc in info["documents"]:
        for i in ids:
            if i not in have.get(doc, ()):
                veto("documents", f"{i} needs {doc} to enter", LOGISTICS, doc, i)

    # transport
    tickets, earliest, latest = {}, {}, {}
    for leg in plan.get("transport", []):
        t = WORLD.transport.get(leg.get("transport_id"))
        if not t or t["city"] != dest:
            veto("grounding", f"this transport does not exist for {dest}", LOGISTICS, leg.get("transport_id"))
            continue
        want = start if t["direction"] == "outbound" else end
        if leg.get("date") != str(want):
            veto("transport", f"the {t['direction']} date must be {want}, not {leg.get('date')}", LOGISTICS, t["id"])
        if official.dow(want) not in t["days"]:
            veto("transport", f"does not run on {want} ({official.dow(want)})", LOGISTICS, t["id"])
        for i in known(leg.get("traveler_ids", []), t["id"], LOGISTICS):
            tickets.setdefault((i, t["direction"]), []).append(t["id"])
            (earliest if t["direction"] == "outbound" else latest)[i] = time_limits(t, dest)
    for i, direction in product(ids, ("outbound", "return")):
        n = len(tickets.get((i, direction), []))
        if n != 1:
            veto("missing_part", f"{i} has {n} {direction} tickets, exactly 1 is needed", LOGISTICS, None, i)

    # lodging
    beds = {}
    for lo in plan.get("lodging", []):
        h = WORLD.hotels.get(lo.get("hotel_id"))
        if not h or h["city"] != dest:
            veto("grounding", f"this hotel does not exist in {dest}", LOGISTICS, lo.get("hotel_id"))
            continue
        try:
            check_in, check_out = official.d_of(lo["check_in"]), official.d_of(lo["check_out"])
        except (KeyError, TypeError, ValueError):
            veto("lodging", "check_in and check_out must be valid dates", LOGISTICS, h["id"])
            continue
        if check_out <= check_in:
            veto("lodging", "check_out must be after check_in", LOGISTICS, h["id"])
            continue
        if check_in < start or check_out > end:
            veto("lodging", "the stay is outside the trip dates", LOGISTICS, h["id"])
        for room in lo.get("rooms", []):
            size = RULES["room_types"].get(room.get("room_type"))
            if size is None or room["room_type"] not in h["room_price_per_night"]:
                veto("grounding", f"room type {room.get('room_type')!r} does not exist", LOGISTICS, h["id"])
                continue
            who = known(room.get("traveler_ids", []), h["id"], LOGISTICS)
            if not who:
                veto("lodging", "a room has nobody in it", LOGISTICS, h["id"])
            if len(room.get("traveler_ids", [])) > size:
                veto("lodging", f"{len(room['traveler_ids'])} people in a {room['room_type']} room", LOGISTICS, h["id"])
            for i in who:
                limit = people[i]["max_steps"]
                if limit is not None and h["steps"] > limit:
                    veto("steps", f"{h['steps']} steps, {i} can climb {limit}", LOGISTICS, h["id"], i)
                for n in range((check_out - check_in).days):
                    key = (i, check_in + dt.timedelta(days=n))
                    beds[key] = beds.get(key, 0) + 1
    for i, night in product(ids, dates[:-1]):
        if beds.get((i, night), 0) != 1:
            veto("missing_part", f"{i} has {beds.get((i, night), 0)} beds on the night of {night}, exactly 1 is needed", LOGISTICS, None, i)

    # activities
    busy = {}
    for day in plan.get("days", []):
        try:
            date = official.d_of(day["date"])
        except (KeyError, TypeError, ValueError):
            veto("timing", f"invalid date {day.get('date')!r}", ITINERARY)
            continue
        if date not in dates:
            veto("timing", f"{date} is outside the trip", ITINERARY)
        for it in day.get("items", []):
            a = WORLD.acts.get(it.get("activity_id"))
            if not a or a["city"] != dest:
                veto("grounding", f"this activity does not exist in {dest}", ITINERARY, it.get("activity_id"))
                continue
            hours = opening(a, date)
            if not hours:
                veto("opening_hours", f"closed on {date} ({official.dow(date)})", ITINERARY, a["id"])
                continue
            try:
                s, e = official.tmin(it["start"]), official.tmin(it["end"])
            except (KeyError, AttributeError, ValueError):
                veto("timing", "start and end must be HH:MM", ITINERARY, a["id"])
                continue
            if s < official.tmin(hours[0]) or e > official.tmin(hours[1]):
                veto("opening_hours", f"open {hours[0]}-{hours[1]} on {date}, planned {it['start']}-{it['end']}", ITINERARY, a["id"])
            if e - s < a["duration_min"]:
                veto("timing", f"needs {a['duration_min']} minutes, planned {e - s}", ITINERARY, a["id"])
            if fixed_start(a) and it["start"] != fixed_start(a):
                veto("timing", f"leaves once a day at {fixed_start(a)}, planned {it['start']}", ITINERARY, a["id"])
            who = known(it.get("traveler_ids", []), a["id"], ITINERARY)
            if not who:
                veto("missing_part", f"nobody is assigned to it on {date}", ITINERARY, a["id"])
            for i in who:
                t = people[i]
                if t["max_steps"] is not None and a["steps"] > t["max_steps"]:
                    veto("steps", f"{a['steps']} steps, {i} can climb {t['max_steps']}", ITINERARY, a["id"], i)
                if t["dietary"] == "vegetarian" and a["category"] == "food" and not a["vegetarian_ok"]:
                    veto("diet", f"{i} is vegetarian and this place does not suit vegetarians", ITINERARY, a["id"], i)
                if date == start and s < earliest.get(i, 0):
                    veto("timing", f"{i} is available only from {hhmm(earliest[i])} on {date}, planned start {it['start']}", ITINERARY, a["id"], i)
                if date == end and e > latest.get(i, 24 * 60):
                    veto("timing", f"{i} must leave by {hhmm(latest[i])} on {date}, planned end {it['end']}", ITINERARY, a["id"], i)
                for s2, e2, other in busy.get((i, date), []):
                    if s < e2 and s2 < e:
                        veto("timing", f"{i} is also in {other} at the same time on {date}", ITINERARY, a["id"], i)
                busy.setdefault((i, date), []).append((s, e, a["id"]))

    # budget
    cost = cost_calculator(scn, plan)
    spent = sum(cost["by_category"][k] for k in LOGISTICS_COSTS)
    over_logistics = bool(frame) and spent > frame["logistics_max"]
    owner = LOGISTICS if stage == "logistics" or over_logistics else ITINERARY
    if "budget" not in relaxes and cost["total"] > scn["group_budget_ils"]:
        veto("budget", f"the total is {cost['total']}, the group budget is {scn['group_budget_ils']}", owner)
    if "budget" not in relaxes or cap_is_possible(scn, dest, ids):
        # Going over the group budget is not a reason to break a personal cap that can be kept.
        for i in ids:
            cap = people[i]["personal_budget_ils"]
            if cap is not None and cost["per_traveler"][i] > cap:
                veto("personal_budget", f"{i} pays {cost['per_traveler'][i]}, the cap is {cap}", owner, None, i)
    if over_logistics:
        veto("budget_frame", f"transport, lodging, documents and local transport cost {spent}, the frame is {frame['logistics_max']}", LOGISTICS)
    if frame and cost["by_category"]["activities"] > frame["activities_max"]:
        veto("budget_frame", f"activities cost {cost['by_category']['activities']}, the frame is {frame['activities_max']}", ITINERARY)

    # Safety net: if the official checks fail and we found nothing, do not let the plan through.
    if not vetoes:
        fails = official_fails(scn, plan, relaxes)
        for f in fails:
            veto("official_validator", f, owner)
    return vetoes


def official_fails(scn, plan, relaxes=()):
    p = dict(copy.deepcopy(plan), _relax=list(relaxes), budget={"total": (cost_calculator(scn, plan) or {}).get("total", 0)})
    fails = []
    official.compute(WORLD, scn, p, fails)
    return fails


# ---------------------------------------------------------------- facts for the planning agents

def logistics_facts(scn, traveler_ids=None, relaxes=()):
    """What Logistics can choose from, with prices for the whole stay already calculated."""
    dates = trip_dates(scn)
    nights = len(dates) - 1
    people = [t for t in scn["travelers"] if not traveler_ids or t["id"] in traveler_ids]
    check = destination_check(scn, traveler_ids, relaxes)
    options = {}
    for dest, result in check.items():
        if not result["possible"]:
            continue
        info = RULES["destinations"][dest]
        legs = [t for t in WORLD.transport.values() if t["city"] == dest]
        pairs = [{"outbound": o["id"], "return": r["id"], "mode": f"{o['mode']} + {r['mode']}",
                  "price_per_person": o["price_pp"] + r["price_pp"],
                  "price_for_everyone": (o["price_pp"] + r["price_pp"]) * len(people),
                  "first_day_activities_from": hhmm(time_limits(o, dest)), "last_day_activities_until": hhmm(time_limits(r, dest))}
                 for o in legs for r in legs if o["direction"] == "outbound" and r["direction"] == "return"
                 and official.dow(dates[0]) in o["days"] and official.dow(dates[-1]) in r["days"]]
        hotels = [{"id": h["id"], "name": h["name"], "stars": h["stars"], "steps": h["steps"], "quiet": h["quiet"], "notes": h["notes"],
                   "too_many_steps_for": [t["id"] for t in people if t["max_steps"] is not None and h["steps"] > t["max_steps"]],
                   "single_room_whole_stay": h["room_price_per_night"]["single"] * nights,
                   "double_room_whole_stay": h["room_price_per_night"]["double"] * nights,
                   "double_room_whole_stay_per_person": h["room_price_per_night"]["double"] * nights / 2}
                  for h in WORLD.hotels.values() if h["city"] == dest]
        options[dest] = {"documents_needed": info["documents"],
                         "documents_and_local_transport_per_person": info["local_transport_pp_per_day"] * len(dates)
                         + sum(RULES["documents"][d]["fee_pp_ils"] for d in info["documents"]),
                         "lunches_and_dinners_per_person": {i: m["meals"] * m["price_of_one"] for i, m in main_meals(scn, dest, traveler_ids).items()},
                         "transport_pairs": pairs, "hotels": hotels,
                         "cheapest_rooms": rooms_table(scn, dest, traveler_ids),
                         "cheapest_rooms_with_nobody_alone_in_a_hotel": rooms_table(scn, dest, traveler_ids, company=True),
                         **({"cheapest_rooms_with_noa_not_in_a_noisy_hotel": rooms_table(scn, dest, traveler_ids, calm=True)}
                            if not any(h["quiet"] for h in WORLD.hotels.values() if h["city"] == dest) else {}),
                         "activities": [{"id": a["id"], "category": a["category"], "price_pp": a["price_pp"], "steps": a["steps"], "quiet": a["quiet"]}
                                        for a in WORLD.acts.values() if a["city"] == dest]}
    return {"destinations": check, "comparison": destination_comparison(scn, traveler_ids, relaxes), "options": options}


def itinerary_facts(scn, logistics, frame=None, relaxes=()):
    """What Itinerary can choose from: hours, who can join, when each person is free, and the money left."""
    dates, dest = trip_dates(scn), logistics["destination"]
    cost = cost_calculator(scn, dict(logistics, days=[]))
    ids = list(cost["per_traveler"])
    limits = {i: {"first_day_from": None, "last_day_until": None} for i in ids}
    for leg in logistics["transport"]:
        t = WORLD.transport[leg["transport_id"]]
        for i in leg["traveler_ids"]:
            limits[i]["first_day_from" if t["direction"] == "outbound" else "last_day_until"] = hhmm(time_limits(t, dest))
    # When Noa might go over the group budget, the only limit is the Travel Agent's frame.
    left = frame["activities_max"] if "budget" in relaxes else scn["group_budget_ils"] - cost["total"]
    money = min(left, frame["activities_max"]) if frame else left
    meals = meal_money(scn, dict(logistics, days=[]), relaxes)
    besides = {"group": money - meals["estimate_for_everyone"], **{i: c - meals["estimate"][i] for i, c in meals["left_of_personal_cap"].items()}} if meals["keep"] else None
    return {"dates": [f"{d} {official.dow(d)}" for d in dates], "time_limits": limits,
            "lunches_and_dinners": meals["missing"], "money_besides_lunches_and_dinners": besides,
            "money_for_activities": money,
            "money_for_activities_of_capped_travelers": {t["id"]: t["personal_budget_ils"] - cost["per_traveler"][t["id"]]
                                                         for t in scn["travelers"] if t["id"] in ids and t["personal_budget_ils"] is not None},
            "activities": activity_table(scn, dest)}


# ---------------------------------------------------------------- facts for judging reasons

def must_disclose(scn, plan, stage="full", relaxes=()):
    """Things Noa has to be told about in `tradeoffs`. Code finds them, the model checks the text."""
    ids = plan.get("traveler_ids") or [t["id"] for t in scn["travelers"]]
    out = []
    given_up = {"budget": f"the total is above the group budget of {scn['group_budget_ils']} ILS",
                "abroad_only": "the destination is not abroad, although management requires it",
                "passport": f"the plan works only if every traveler has a passport valid until {passport_needed_until(scn, plan['destination'])}, and not everyone has one now",
                "everyone_travels": "these travelers do not go: " + ", ".join(t["id"] for t in scn["travelers"] if t["id"] not in ids)}
    out += [{"traveler_id": "noa", "what": given_up[r], "return_to": LOGISTICS} for r in relaxes]
    rooms = [(lo["hotel_id"], r) for lo in plan.get("lodging", []) for r in lo.get("rooms", [])]
    if "noa" in ids and any("noa" in r.get("traveler_ids", []) and not WORLD.hotels.get(h, {}).get("quiet") for h, r in rooms):
        out.append({"traveler_id": "noa", "what": "Noa asked for quiet and her hotel is not quiet", "return_to": LOGISTICS})
    calmer = noa_out_of_a_noisy_hotel(scn, plan, relaxes)
    if calmer:
        out.append({"traveler_id": "noa", "return_to": LOGISTICS,
                    "what": f"the notes of Noa's hotel {calmer['noa_now_in']} say it is noisy, and within all the limits she could be in {calmer['noa_would_be_in']}, "
                            f"which is not noted as noisy: " + "; ".join(calmer["rooms"]) + f". The group would pay {calmer['group_pays_more']} ILS more. "
                            "Noa has to be told this option and its price"})
    valid_swaps = [s for s in room_swaps(scn, plan, relaxes) if s["ok"]]
    for h, r in rooms:
        if r.get("room_type") == "single" and r.get("traveler_ids"):
            i = r["traveler_ids"][0]
            others = [x for s in valid_swaps if i in s["swap"] for x in s["swap"] if x != i]
            if others:
                out.append({"traveler_id": i, "return_to": LOGISTICS,
                            "what": f"{i} sleeps alone, and {', '.join(others)} could take the single room instead within all the limits"})
    cheaper = cheaper_rooms(scn, plan, relaxes)
    if cheaper:
        changes = ", ".join(f"{i} {'+' if c > 0 else '-'}{abs(c):g}" for i, c in cheaper["change_in_cost"].items())
        out.append({"traveler_id": "noa", "return_to": LOGISTICS,
                    "what": f"the same hotels with another division of the rooms cost the group {cheaper['group_saves']} ILS less, within all the limits: "
                            + "; ".join(cheaper["rooms"]) + f". Change in cost of each traveler, in ILS: {changes}. "
                            "Noa has to be told the division, how much the group saves, and who pays more"})
    if not relaxes:
        for dest, c in destination_comparison(scn, ids).items():
            if dest != plan["destination"]:
                e = c["fair_example"]
                out.append({"traveler_id": "noa", "return_to": LOGISTICS,
                            "what": f"{dest} was also possible, and a fair price for it is {e['cost_without_activities']} ILS before activities"
                                    + (", with Noa in a quiet hotel" if e["noa_in_a_quiet_hotel"] else "")
                                    + f". This leaves {e['left_of_group_budget']} ILS of the group budget. Noa has to be told both that it was possible and this price"})
    if stage == "logistics":
        return out
    joined = {}
    for day in plan.get("days", []):
        for it in day.get("items", []):
            for i in it.get("traveler_ids", []):
                joined.setdefault(i, []).append((day.get("date"), WORLD.acts.get(it.get("activity_id"), {}).get("category")))
    for i, category, wish in (("noa", "nature", "nature"), ("itai", "nightlife", "nightlife")):
        if i in ids and category not in [c for _, c in joined.get(i, [])]:
            out.append({"traveler_id": i, "what": f"{i} asked for {wish} and has no {category} activity", "return_to": ITINERARY})
    for day in plan.get("days", []):
        for it in day.get("items", []):
            a = WORLD.acts.get(it.get("activity_id"))
            for i in against_wish(scn, a) if a else []:
                if i in it.get("traveler_ids", []):
                    out.append({"traveler_id": i, "return_to": ITINERARY,
                                "what": f"{i} asked for quiet and is in {a['id']} on {day.get('date')}, which is not quiet. Noa has to be told that it goes against this wish, and why {i} is in it"})
    for i in ids:
        nights = [date for date, category in joined.get(i, []) if category == "nightlife"]
        if nights and i not in [t["id"] for t in scn["travelers"] if "חיי לילה" in t["wishes"]]:
            out.append({"traveler_id": i, "return_to": ITINERARY,
                        "what": f"{i} did not ask for nightlife and is in it on {', '.join(nights)}. Noa has to be told that {i} did not ask for it, so that she can check with {i}"})
    visits = {}
    for day in plan.get("days", []):
        for it in day.get("items", []):
            if WORLD.acts.get(it.get("activity_id"), {}).get("category") not in ("food", "nightlife"):
                for i in it.get("traveler_ids", []):
                    visits.setdefault((i, it.get("activity_id")), []).append(day.get("date"))
    for (i, activity), when in visits.items():
        if len(when) > 1:
            out.append({"traveler_id": i, "return_to": ITINERARY,
                        "what": f"{i} does {activity} more than once, on {', '.join(when)}. Noa has to be told that it is a second visit"})
    for date in map(str, trip_dates(scn)):
        idle = [i for i in ids if date not in [d for d, _ in joined.get(i, [])]]
        if idle:
            who = "everyone" if len(idle) == len(ids) else ", ".join(idle)
            out.append({"traveler_id": None, "what": f"no activity on {date} for {who}", "return_to": ITINERARY})
    return out


def against_wish(scn, activity):
    """Travelers who asked for quiet, for an activity that is not quiet. Meals do not count, because no restaurant in the data is quiet."""
    return [t["id"] for t in scn["travelers"] if "שקט" in t["wishes"] and not activity["quiet"] and activity["category"] != "food"]


def activity_table(scn, dest):
    """Every activity in the destination, with its hours on each trip date and who cannot join."""
    table = []
    for a in WORLD.acts.values():
        if a["city"] != dest:
            continue
        hours = {f"{d} {official.dow(d)}": "-".join(opening(a, d)) if opening(a, d) else "closed" for d in trip_dates(scn)}
        table.append({**{k: a[k] for k in ("id", "name", "category", "price_pp", "duration_min", "steps", "quiet", "vegetarian_ok", "notes")},
                      "hours": hours, "fixed_start": fixed_start(a),
                      "against_wish_of": against_wish(scn, a),
                      "cannot_join": [t["id"] for t in scn["travelers"]
                                      if (t["max_steps"] is not None and a["steps"] > t["max_steps"])
                                      or (t["dietary"] == "vegetarian" and a["category"] == "food" and not a["vegetarian_ok"])]})
    return table


def cost_before_days(scn, plan):
    """What Logistics spends. Its reasons are checked again after the days are added, and must be compared with this."""
    cost = cost_calculator(scn, dict(plan, days=[]))
    return {"total": cost["total"], "per_traveler": cost["per_traveler"], "left_of_group_budget": scn["group_budget_ils"] - cost["total"],
            "left_of_personal_cap": {t["id"]: t["personal_budget_ils"] - cost["per_traveler"][t["id"]] for t in scn["travelers"]
                                     if t["id"] in cost["per_traveler"] and t["personal_budget_ils"] is not None}}


def reason_facts(scn, plan, stage="full", relaxes=()):
    """Calculated facts, so that the model compares claims with numbers instead of doing the math."""
    dest = plan["destination"]
    return {
        "destinations": destination_check(scn, plan.get("traveler_ids"), relaxes),
        "comparison": destination_comparison(scn, plan.get("traveler_ids"), relaxes),
        "cost": cost_calculator(scn, plan),
        "budget": budget_status(scn, plan),
        "cost_before_meals_and_activities": cost_before_days(scn, plan),
        "transport_options": transport_options(scn, plan),
        "room_swaps": room_swaps(scn, plan, relaxes),
        "cheaper_rooms": cheaper_rooms(scn, plan, relaxes),
        "cheapest_rooms": rooms_table(scn, dest, plan.get("traveler_ids")),
        "cheapest_rooms_with_nobody_alone_in_a_hotel": rooms_table(scn, dest, plan.get("traveler_ids"), company=True),
        "noa_out_of_a_noisy_hotel": noa_out_of_a_noisy_hotel(scn, plan, relaxes),
        "upgrades": upgrades(scn, plan, relaxes) if stage == "full" else None,
        "meals": meal_money(scn, dict(plan, days=[]) if stage == "logistics" else plan, relaxes),
        "must_disclose": must_disclose(scn, plan, stage, relaxes),
        "who_does_what": {i: [f"{day['date']} {it['start']} {it['activity_id']} {WORLD.acts[it['activity_id']]['name']}"
                              for day in plan.get("days", []) for it in day["items"] if i in it["traveler_ids"]]
                          for i in plan.get("traveler_ids") or [t["id"] for t in scn["travelers"]]},
        "transport": [t for t in WORLD.transport.values() if t["city"] == dest],
        "hotels": [h for h in WORLD.hotels.values() if h["city"] == dest],
        "activities": activity_table(scn, dest),
        "rules": RULES,
    }
