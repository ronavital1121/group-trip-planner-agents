"""Stage 1: run the official validator's plan checks on the single agent's outputs."""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACK = REPO / "instructions_and_data"
sys.path.insert(0, str(PACK / "selfValidationTool"))
sys.dont_write_bytecode = True
import validate as v  # noqa: E402

world = v.World(str(PACK / "data"))
runs = REPO / "your_solution/stage1-single-agent/runs"
for raw in sorted([*runs.glob("output_*_original.json"), *runs.glob("raw_*.txt")]):
    sid = raw.stem.split("_")[1]
    text = raw.read_text(encoding="utf-8")
    print(f"=== {sid} ===")
    try:
        plan = json.loads(text)
    except ValueError as e:
        print(f"✗ output is not pure JSON: {e}")
        plan = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
    scn = v.load(str(PACK / "scenarios" / f"{sid}.json"))
    fails, warns = v.check_trip_plan(world, scn, plan)
    print("status:", plan.get("status"), "| destination:", plan.get("destination"))
    print("claimed:", plan.get("budget"))
    print("computed:", plan.get("_computed"))
    for x in fails:
        print("✗", x)
    for x in warns:
        print("!", x)
