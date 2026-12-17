"""Compare rule_checker with the official validator on thousands of randomly broken plans.

Usage: python your_solution/yourProjectCode/test_tools.py
"""
import copy
import random
from collections import Counter

import tools as t

# Rules we check and the official validator does not.
OURS_ONLY = ("leaves once a day", "nobody", "is not a traveler", "outside the trip dates")


def break_plan(plan, rng):
    p = copy.deepcopy(plan)
    for _ in range(rng.randint(1, 3)):
        kind = rng.choice(["dest", "hotel", "transport", "date", "drop", "activity", "time", "room", "people", "checkout"])
        items = [i for d in p["days"] for i in d["items"]]
        if kind == "dest":
            p["destination"] = rng.choice(["ETH", "ATH", "LON", "XXX"])
        elif kind == "hotel":
            rng.choice(p["lodging"])["hotel_id"] = rng.choice([*t.WORLD.hotels, "H-FAKE"])
        elif kind == "transport":
            rng.choice(p["transport"])["transport_id"] = rng.choice([*t.WORLD.transport, "T-FAKE"])
        elif kind == "date":
            rng.choice(p["days"])["date"] = rng.choice(["2027-03-10", "2027-03-12", "2027-03-13", "2027-03-26"])
        elif kind == "drop":
            who = rng.choice(rng.choice([p["transport"], [r for l in p["lodging"] for r in l["rooms"]]]))["traveler_ids"]
            if len(who) > 1:
                who.pop()
        elif kind == "activity":
            rng.choice(items)["activity_id"] = rng.choice([*t.WORLD.acts, "A-FAKE"])
        elif kind == "time":
            rng.choice(items).update(start=f"{rng.randint(6, 20):02d}:00", end=f"{rng.randint(10, 23):02d}:30")
        elif kind == "room":
            rng.choice(rng.choice(p["lodging"])["rooms"])["room_type"] = rng.choice(["single", "double", "suite"])
        elif kind == "people":
            rng.choice(items)["traveler_ids"] = rng.sample(["noa", "dana", "itai", "ran", "yael"], 3)
        elif kind == "checkout":
            rng.choice(p["lodging"])["check_out"] = rng.choice(["2027-03-14", "2027-03-11", "2027-03-24"])
    return p


def main():
    rng, seen = random.Random(1), Counter()
    runs = t.REPO / "your_solution/stage1-single-agent/runs"
    for sid in ("s2", "s3"):
        scn, plan = t.load_scenario(sid), t.official.load(str(runs / f"output_{sid}_en.json"))
        assert t.rule_checker(scn, plan) == [], t.rule_checker(scn, plan)
        for _ in range(3000):
            p = break_plan(plan, rng)
            for relaxes in ((), ("budget", "passport")):
                ours = t.rule_checker(scn, p, relaxes=relaxes)
                theirs = t.official_fails(scn, p, relaxes)
                assert not any(v["rule"] == "official_validator" for v in ours), (ours, p)
                assert not theirs or ours, (theirs, p)
                extra = [v for v in ours if not any(s in v["reason"] for s in OURS_ONLY)
                         and not (relaxes and v["rule"] == "personal_budget")]  # we keep caps that can be kept
                assert theirs or not extra, (extra, p)
                seen.update({v["rule"] for v in ours} or {"(valid)"})
    print("rule_checker agrees with the official validator on every plan. Rules hit:", dict(seen))


if __name__ == "__main__":
    main()
