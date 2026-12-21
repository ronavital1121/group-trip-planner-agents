"""Turns a finished trip_plan into a page that Noa can read: names instead of IDs.

Usage: python your_solution/yourProjectCode/noa_page.py s1 s2 s3 s4
Writes your_solution/outputs/for_noa/<id>.md. The Travel Agent also does this after every run.

No model is called. Everything on the page comes from the plan and the data files.
"""
import re
import sys

import tools
from tools import official

OUTPUTS = tools.REPO / "your_solution" / "outputs"
CITIES = {"ETH": "Eilat", "ATH": "Athens", "LON": "London"}
# The data has only Hebrew names. These are fixed translations. An ID that is not here keeps its Hebrew name.
NAMES = {
    "H-ETH-1": "Yam Suf", "H-ETH-2": "HaTayelet Hotel", "H-ETH-3": "HaHar",
    "H-ATH-1": "Plaka Boutique Hotel", "H-ATH-2": "Metropolis Hotel", "H-ATH-3": "Monastiraki Hostel",
    "H-LON-1": "Kings Cross Hotel", "H-LON-2": "Notting Hill Boutique House", "H-LON-3": "Chelsea Budget Lodge",
    "A-ETH-01": "Coral Beach snorkeling", "A-ETH-02": "Eilat Mountains jeep tour", "A-ETH-03": "Underwater Observatory",
    "A-ETH-04": "Red Sea sunset cruise", "A-ETH-05": "HaNamal", "A-ETH-06": "HaPardes", "A-ETH-07": "Almog Bar and Club",
    "A-ETH-08": "Spa and mineral pool", "A-ETH-09": "HaEsh", "A-ETH-10": "Promenade cocktail bars",
    "A-ATH-01": "Acropolis", "A-ATH-02": "Acropolis Museum", "A-ATH-03": "Plaka and Monastiraki walking tour",
    "A-ATH-04": "Mount Lycabettus by cable car", "A-ATH-05": "Temple of Poseidon at Sounion", "A-ATH-06": "Plaka Taverna",
    "A-ATH-07": "Souvlaki Grill", "A-ATH-08": "Gazi bars", "A-ATH-09": "Historic hammam and spa", "A-ATH-10": "Rooftop dinner with Acropolis view",
    "A-LON-01": "British Museum", "A-LON-02": "Kew Gardens", "A-LON-03": "Tower of London", "A-LON-04": "Hyde Park and Kensington Gardens",
    "A-LON-05": "Vegetarian Indian restaurant", "A-LON-06": "Pub steakhouse", "A-LON-07": "West End show", "A-LON-08": "Soho cocktail bar",
    "A-LON-09": "Thames cruise", "A-LON-10": "Camden Market",
    "DOC-UK-ETA": "UK entry authorization (ETA)",
}
KINDS = {"A-ETH-05": "fish restaurant", "A-ETH-06": "vegetarian restaurant", "A-ETH-09": "meat restaurant"}
GIVES_UP = {"budget": "The group budget has to be raised", "passport": "A passport has to be renewed before the trip",
            "abroad_only": "Management gives up the rule that the trip is abroad", "everyone_travels": "Not everyone comes"}
ITEMS = {x["id"]: x for kind in ("transport", "hotels", "activities") for x in official.load(str(tools.PACK / "data" / f"{kind}.json"))}
MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
ID = r"(?:T|H|A)-[A-Z]{3}-[A-Z]?\d+|DOC-[A-Z]+-[A-Z]+"


def name(item_id):
    item = ITEMS.get(item_id, {})
    if item_id.startswith("T-") and item:
        return f"the {item['depart']} {item['mode']}"
    return NAMES.get(item_id) or item.get("name") or item_id


def day(date, weekday=True):
    d = official.d_of(str(date))
    return f"{d:%a} {d.day} {d:%B}" if weekday else f"{d.day} {d:%B %Y}"


def money(n):
    return f"{n:,} ILS"


def readable(text, scn, dest=None):
    """The same sentence, with names and dates that a person can read. Nothing is added or left out."""
    # the agents sometimes shorten T-ETH-R2 to R2: "The F2 outbound flight" -> "The 15:00 flight"
    text = re.sub(r"(?<![\w-])(?:([Tt])he )?([A-Z]\d)\b(?: (?:outbound |return )?(?:flight|bus|train)\b)?",
                  lambda m: (m[1] or "t") + name(f"T-{dest}-{m[2]}")[1:] if f"T-{dest}-{m[2]}" in ITEMS else m[0], text)
    trip = {str(d) for d in tools.trip_dates(scn)}
    # "2027-03-08, 09 and 11" -> three full dates
    text = re.sub(r"(\d{4}-\d\d-)(\d\d)((?:, \d\d)*,? and \d\d)(?![\d:.,-]*\d| ILS)",
                  lambda m: m[1] + m[2] + re.sub(r"\d\d", lambda d: m[1] + d[0] if m[1] + d[0] in trip else d[0], m[3]), text)
    text = re.sub(rf" \((?:{ID})(?:(?:, | and )(?:{ID}))*\)", "", text)  # "the spa (A-ETH-08)" -> "the spa"
    text = re.sub(r"\b(trip|snorkeling|spa|cruise|observatory) A-[A-Z]{3}-\d+", r"\1", text)  # "the jeep trip A-ETH-02" -> "the jeep trip"
    text = re.sub(r"\bFlights (?=T-)", "", text)  # the name already says "flight"
    text = re.sub(r"\b[Tt]he (T-[A-Z]{3}-[A-Z]\d)\b", r"\1", text)  # the name already has "the"
    text = re.sub(r"\b(T-[A-Z]{3}-[A-Z]\d) (?:outbound |return )?(?:flight|bus|train)\b", r"\1", text)  # and "flight"
    text = re.sub(r"\b(return|outbound) (T-[A-Z]{3}-[A-Z]\d)\b", r"\1 (\2)", text)
    text = re.sub(rf"\ban ({ID})", lambda m: ("an " if name(m[1])[0] in "AEIOU" else "a ") + name(m[1]), text)
    text = re.sub(ID, lambda m: name(m.group()), text)
    text = re.sub(r"(?<=\. )the (?=\d\d:\d\d)", "The ", text)
    text = re.sub(r"\b([\w ]+), (?:the )?\1(?=[.,])", r"\1", text, flags=re.I)
    text = re.sub(r"\b(ETH|ATH|LON)\b", lambda m: CITIES[m.group()], text)
    text = re.sub(r"\b(Eilat|Athens|London) \(\1\)", r"\1", text)  # "London (LON)" -> "London", not "London (London)"
    text = re.sub(r"(?<![\d,.-])\d{4,6}(?![\d-])", lambda m: m.group() if re.search(MONTH + " $", text[:m.start()]) else f"{int(m.group()):,}", text)
    text = re.sub(r"((?:Sun|Mon|Tues|Wednes|Thurs|Fri|Satur)day )?(\d{4}-\d\d-\d\d)",
                  lambda m: (m[1] + day(m[2]).split(" ", 1)[1] if m[1] else day(m[2])) if m[2] in trip else (m[1] or "") + day(m[2], False), text)
    text = re.sub(r"(?<![\d-])(0[1-9]|1[0-2])-([0-3]\d)(?![\d-])", lambda m: day(f"{next(iter(trip))[:4]}-{m[1]}-{m[2]}"), text)  # a date without a year
    text = re.sub(r"\b((Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*day(?: [a-z]+)?) \2 (?=\d)", r"\1 ", text)  # "Friday morning Fri 12 March" -> "Friday morning 12 March"
    # field names of the facts, in plain words
    text = re.sub(r"\bin (?:its )?cannot_join(?: list)?", "among the people who cannot join it", text)
    text = re.sub(r"\bin too_many_steps_for\b", "among the people for whom it has too many steps", text)
    text = re.sub(r"\b([a-z]+)_([a-z]+)\b", r"\1 \2", text)  # "fair_example" -> "fair example"
    for t in scn["travelers"]:
        text = re.sub(rf"\b{t['id']}\b", t["id"].capitalize(), text)
    return re.sub(r"(^|[.:!?] )([a-z])", lambda m: m[1] + m[2].upper(), text) if text[:1].islower() else text


def people(ids, everyone):
    return "Everyone" if set(ids) == set(everyone) else ", ".join(i.capitalize() for i in ids)


def plan_lines(scn, plan, level="##", fold=False):
    everyone, cost = plan["traveler_ids"], tools.cost_calculator(scn, plan)
    out = [f"{level} Getting there and back", "", "| Date | Trip | Who |", "|---|---|---|"]
    for t in plan["transport"]:
        x = ITEMS[t["transport_id"]]
        places = [{"TLV": "Tel Aviv", **CITIES}.get(x[k], x[k]) for k in ("from", "to")]
        out.append(f"| {day(t['date'])} | {x['mode'].capitalize()}, {places[0]} {x['depart']} to {places[1]} {x['arrive']} | {people(t['traveler_ids'], everyone)} |")
    for d in plan["documents"]:
        out += ["", f"**Before the trip:** {name(d['doc_id'])}, for {people(d['traveler_ids'], everyone).lower() if len(d['traveler_ids']) == len(everyone) else people(d['traveler_ids'], everyone)}."]

    out += ["", f"{level} Who sleeps where", "", "| Hotel | Dates | Rooms |", "|---|---|---|"]
    for lo in plan["lodging"]:
        h = ITEMS[lo["hotel_id"]]
        about = f"{h['stars']} stars, {'quiet' if h['quiet'] else 'not quiet'}, {h['steps'] or 'no'} steps"
        rooms = "<br>".join(f"{r['room_type'].capitalize()}: {', '.join(i.capitalize() for i in r['traveler_ids'])}" for r in lo["rooms"])
        out.append(f"| {name(lo['hotel_id'])} ({about}) | {day(lo['check_in'])} to {day(lo['check_out'])} | {rooms} |")

    out += ["", f"{level} Day by day", "", "Breakfast is included in the hotel.", "", "| Day | Time | What | Who | Price per person |", "|---|---|---|---|---|"]
    for d in plan["days"]:
        if not d["items"]:
            out.append(f"| {day(d['date'])} | | Nothing planned | | |")
        for n, i in enumerate(sorted(d["items"], key=lambda i: i["start"])):
            a = i["activity_id"]
            what = name(a) + (f" ({KINDS[a]})" if a in KINDS else "")
            price = ITEMS[a]["price_pp"]
            out.append(f"| {'' if n else day(d['date'])} | {i['start']}-{i['end']} | {what} | {people(i['traveler_ids'], everyone)} | {money(price) if price else 'Free'} |")

    caps = {t["id"]: t["personal_budget_ils"] for t in scn["travelers"]}
    out += ["", f"{level} What it costs", "", f"**{money(cost['total'])} in total. The group budget is {money(scn['group_budget_ils'])}.**", "",
            "| Traveler | Cost | Personal limit | Restaurant meals in the plan |", "|---|---|---|---|"]
    for i in everyone:
        meals = sum(i in x["traveler_ids"] and ITEMS[x["activity_id"]]["category"] == "food" for d in plan["days"] for x in d["items"])
        out.append(f"| {i.capitalize()} | {money(cost['per_traveler'][i])} | {money(caps[i]) if caps[i] else 'None'} | {meals} |")

    out += ["", f"{level} What you give up, and what else you can choose", ""]
    if fold:
        out += ["<details>", f"<summary>Open the full list ({len(plan['tradeoffs'])} notes)</summary>", ""]
    for i in everyone:
        mine = [t for t in plan["tradeoffs"] if t["traveler_id"] == i and (fold or t["issue"] != tools.TOGETHER_QUESTION)]
        if mine:
            out += [f"**{'Noa, and the whole group' if i == 'noa' else i.capitalize()}**", ""]
            out += ["- **{}** {} *Why:* {}".format(*(readable(t[k], scn, plan["destination"]) for k in ("issue", "decision", "reason"))) for t in mine] + [""]
    return out + (["</details>", ""] if fold else [])


def passport_renewals(scn, plan):
    needed = str(tools.passport_needed_until(scn, plan["destination"]))
    return [t["id"].capitalize() for t in scn["travelers"] if "passport" in plan["relaxes"] and t["id"] in plan["traveler_ids"] and t["passport_expires"] < needed]


def question_lines(scn, plans):
    """The question in short, from the plans and the data. The full question of the team comes after it, folded."""
    budget, check = scn["group_budget_ils"], tools.destination_check(scn)
    out = ["**Which option do you prefer?**", ""]
    for n, p in enumerate(plans, 1):
        total, low = p["budget"]["total"], check[p["destination"]]["lowest_cost_without_activities"]
        text = f"{n}. **{CITIES[p['destination']]}, {money(total)}.** {'. '.join(GIVES_UP[r] for r in p['relaxes'])}."
        renew = passport_renewals(scn, p)
        if renew:
            text += (f" It is the passport of {' and '.join(renew)}, and it must be valid until at least {day(tools.passport_needed_until(scn, p['destination']), False)}."
                     f" **The price of the new passport is not included**, and "
                     + (f"only {money(budget - total)} of the group budget is left." if total < budget else "this plan already uses the whole group budget, so nothing is left for it."))
        elif total <= budget:
            text += f" {money(budget - total)} of the group budget is left."
        else:
            text += (f" The plan is {money(total - budget)} over the group budget. At least {money(low - budget)} of that cannot be avoided."
                     f" The other {money(total - low)} is the team's choice and can be reduced.")
        out.append(text)
    planned = {(p["destination"], len(p["traveler_ids"])) for p in plans}
    smaller = [f"- {CITIES[o['destination']]} without {' and '.join(i.capitalize() for i in o['left_out'])}: from {money(o['lowest_cost_without_activities'])} before activities."
               for o in tools.relaxation_options(scn) if o["left_out"] and (o["destination"], len(o["traveler_ids"])) not in planned]
    for dest, prices in tools.smaller_group_options(scn).items():
        who = "one traveler, whoever it is" if len(prices) == len(scn["travelers"]) else "one of these travelers: " + ", ".join(i.capitalize() for i in prices)
        smaller.append(f"- {CITIES[dest]} without {who}: from {money(min(prices.values()))} before activities. We do not suggest who would stay home.")
    planned_cities = {p["destination"] for p in plans}
    raised = [f"- {CITIES[o['destination']]} for everyone: from {money(o['lowest_cost_without_activities'])} before activities, so the group budget of {money(budget)} has to be raised."
              for o in tools.relaxation_options(scn) if o["relaxes"] == ["budget"] and not o["left_out"] and o["destination"] not in planned_cities]
    if raised:
        out += ["", "Also possible, but not planned, because it costs more than the budget:", ""] + raised
    if smaller:
        out += ["", "Also possible, but not planned, because not everyone would come:", ""] + smaller
    return out


def other_destinations(scn, plan):
    """If another destination was possible, Noa sees it before anything else, with the same measures as the plan."""
    others = {d: c["fair_example"] for d, c in tools.destination_comparison(scn, plan["traveler_ids"]).items() if d != plan["destination"]}
    if not others:
        return []
    dest, cost, transport = plan["destination"], tools.cost_calculator(scn, plan), [ITEMS[t["transport_id"]] for t in plan["transport"]]
    before = cost["total"] - cost["by_category"]["activities"]
    quiet = any("noa" in r["traveler_ids"] and ITEMS[lo["hotel_id"]]["quiet"] for lo in plan["lodging"] for r in lo["rooms"])
    mine = {"cost_without_activities": before, "left_of_group_budget": scn["group_budget_ils"] - before, "noa_in_a_quiet_hotel": quiet,
            "first_day_activities_from": tools.hhmm(max(tools.time_limits(t, dest) for t in transport if t["direction"] == "outbound")),
            "last_day_activities_until": tools.hhmm(min(tools.time_limits(t, dest) for t in transport if t["direction"] == "return"))}
    columns = {dest: mine, **others}
    yes = lambda v: "Yes" if v else "No"
    rows = {"Cost before activities": lambda d, c: money(c["cost_without_activities"]),
            "Left for activities and meals": lambda d, c: money(c["left_of_group_budget"]),
            "Abroad": lambda d, c: yes(tools.RULES["destinations"][d]["abroad"]),
            "Quiet hotel for Noa": lambda d, c: yes(c["noa_in_a_quiet_hotel"]),
            "First day: free from": lambda d, c: c["first_day_activities_from"],
            "Last day: free until": lambda d, c: c["last_day_activities_until"]}
    names = " and ".join(CITIES[d] for d in others)
    out = [f"## You can also choose {names}", "", f"The team preferred {CITIES[dest]}, but {names} fits the limits too. This is your choice.", "",
           "| | " + " | ".join(CITIES[d] + (" (this plan)" if d == dest else " (an example)") for d in columns) + " |", "|---" * (len(columns) + 1) + "|"]
    return out + [f"| {label} | " + " | ".join(f(d, c) for d, c in columns.items()) + " |" for label, f in rows.items()] + [""]


def together_question(scn, plan):
    """This note is a question that only Noa can answer, so it opens the page."""
    out = []
    for t in plan["tradeoffs"]:
        if t["issue"] == tools.TOGETHER_QUESTION:
            out += ["## A question for you", "", f"**{t['issue']}** {readable(t['decision'], scn)}", "", readable(t["reason"], scn), ""]
    return out


def page(scn, result):
    dates = tools.trip_dates(scn)
    when = f"{day(dates[0])} to {day(dates[-1])} {dates[-1].year}"
    if result["status"] == "feasible":
        out = [f"# Trip to {CITIES[result['destination']]}, {when}", "", "The plan meets all the limits.", ""] + together_question(scn, result) + other_destinations(scn, result) + plan_lines(scn, result)
    else:
        out = [f"# Noa, we need your decision: {when}", "", "No plan meets all the limits, so nothing was chosen for you.", "", "## The question", ""]
        out += question_lines(scn, result["alternatives"])
        out += ["", "<details>", "<summary>The full question, as saved in the plan</summary>", "", readable(result["question_for_human"], scn), "", "</details>", "", "## Why no plan works", ""]
        for dest, r in tools.destination_check(scn).items():
            out.append(f"- **{CITIES[dest]}:** " + readable("; ".join(p["reason"] + (f" ({', '.join(p['traveler_ids'])})" if p.get("traveler_ids") else "") for p in r["problems"]), scn) + ".")
        plans, budget = result["alternatives"], scn["group_budget_ils"]
        quiet = lambda p: any("noa" in r["traveler_ids"] and ITEMS[lo["hotel_id"]]["quiet"] for lo in p["lodging"] for r in lo["rooms"])
        gap = lambda p: p["budget"]["total"] - budget
        rows = {
            "What has to change": lambda p: "; ".join(GIVES_UP[r] for r in p["relaxes"]),
            "Total cost": lambda p: money(p["budget"]["total"]),
            f"Compared with the budget of {money(budget)}": lambda p: money(abs(gap(p))) + (" over" if gap(p) > 0 else " left") + (", before the price of a new passport" if passport_renewals(scn, p) else ""),
            "Who travels": lambda p: people(p["traveler_ids"], [t["id"] for t in scn["travelers"]]),
            "Quiet hotel for Noa": lambda p: "Yes" if quiet(p) else "No",
            "Shared restaurant meals": lambda p: str(sum(ITEMS[i["activity_id"]]["category"] == "food" and len(i["traveler_ids"]) == len(p["traveler_ids"]) for d in p["days"] for i in d["items"])),
        }
        def other_meals(p):
            m = tools.meal_money(scn, p, p["relaxes"])
            return f"About {money(m['estimate_for_everyone'])}" if m["estimate_for_everyone"] else "Every meal is planned"

        rows["Lunches and dinners that are not in the price"] = other_meals
        out += ["", "## The options side by side", "", "| | " + " | ".join(f"{n}. {CITIES[p['destination']]}" for n, p in enumerate(plans, 1)) + " |", "|---" * (len(plans) + 1) + "|"]
        out += [f"| {label} | " + " | ".join(f(p) for p in plans) + " |" for label, f in rows.items()] + [""]
        for n, p in enumerate(plans, 1):
            out += [f"## Option {n}: {CITIES[p['destination']]}", ""] + plan_lines(scn, p, "###", fold=True)
    return "\n".join(out).rstrip() + "\n"


def write_page(scn, result, outputs=OUTPUTS):
    path = outputs / "for_noa" / f"{scn['scenario_id']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page(scn, result), encoding="utf-8")
    return path


if __name__ == "__main__":
    for sid in sys.argv[1:] or ["s1", "s2", "s3", "s4"]:
        print(write_page(tools.load_scenario(sid), official.load(str(OUTPUTS / f"trip_plan_{sid}.json"))))
