"""Stage 1: run the single agent once per scenario and save its raw output.

Usage: python your_solution/yourProjectCode/run_single_agent.py s2 s3
Needs the Claude Code CLI, signed in. Set CLAUDE_BIN if `claude` is not on PATH.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACK = REPO / "instructions_and_data"
STAGE1 = REPO / "your_solution" / "stage1-single-agent"
MODEL = os.environ.get("SINGLE_AGENT_MODEL", "claude-haiku-5-5")


def build_message(scenario_id):
    files = [PACK / "scenarios" / f"{scenario_id}.json"]
    files += [PACK / "data" / f"{n}.json" for n in ("rules", "transport", "hotels", "activities")]
    files.append(PACK / "output-format" / "example_trip_plan.json")
    return "\n\n".join(f"### {f.name}\n{f.read_text(encoding='utf-8')}" for f in files)


def main():
    system = re.search(r"```text\n(.*?)```", (STAGE1 / "prompt.md").read_text(encoding="utf-8"), re.S).group(1)
    out = STAGE1 / "runs"
    out.mkdir(parents=True, exist_ok=True)
    for sid in sys.argv[1:] or ["s2", "s3"]:
        # An empty working directory, so the agent sees only what we send it.
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run(
                [os.environ.get("CLAUDE_BIN", "claude"), "-p", "--model", MODEL, "--system-prompt", system,
                 "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence"],
                input=build_message(sid), capture_output=True, text=True, encoding="utf-8", cwd=empty,
            )
        if r.returncode:
            sys.exit(f"{sid}: claude failed\n{r.stdout}\n{r.stderr}")
        (out / f"raw_{sid}.txt").write_text(r.stdout, encoding="utf-8")
        print(f"{sid}: saved raw_{sid}.txt ({len(r.stdout)} chars)")


if __name__ == "__main__":
    main()
