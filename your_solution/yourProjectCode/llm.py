"""Call a model through the Claude Code CLI (uses your existing login, no API key needed)."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

for line in (Path(__file__).with_name(".env").read_text(encoding="utf-8").splitlines() if Path(__file__).with_name(".env").exists() else []):
    name, _, value = line.partition("=")
    if value.strip() and not name.strip().startswith("#"):
        os.environ.setdefault(name.strip(), value.strip())

DEFAULT_MODEL = "claude-sonnet-5-5"
AGENTS = Path(__file__).resolve().parents[1] / "stage3-agents"


def claude_bin():
    found = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if not found:
        raise SystemExit("Claude Code CLI not found. Install it, or set CLAUDE_BIN to its full path.")
    return found


def model_for(agent):
    """CONTROL_MODEL, LOGISTICS_MODEL and so on override AGENT_MODEL."""
    return os.environ.get(f"{agent.upper()}_MODEL") or os.environ.get("AGENT_MODEL") or DEFAULT_MODEL


def prompt_of(agent):
    """The prompt is the ```text block in the agent's agent.md, so the document is what really runs."""
    text = (AGENTS / agent / "agent.md").read_text(encoding="utf-8")
    return re.search(r"```text\n(.*?)```", text, re.S).group(1)


def ask_json(agent, message, prompt=None):
    """Send one message and return the JSON object in the answer. Retries once if it is not valid JSON."""
    user = json.dumps(message, ensure_ascii=False)
    for _ in range(2):
        # An empty working directory, so the agent sees only what we send it.
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run(
                [claude_bin(), "-p", "--model", model_for(agent), "--system-prompt", prompt or prompt_of(agent),
                 "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence"],
                input=user, capture_output=True, text=True, encoding="utf-8", cwd=empty, timeout=900)
        if r.returncode:
            raise RuntimeError(f"{agent}: claude failed\n{r.stdout}\n{r.stderr}")
        m = re.search(r"\{.*\}", r.stdout, re.S)
        try:
            return json.loads(m.group(0))
        except (AttributeError, ValueError):
            user += "\n\nYour last answer was not one valid JSON object. Return only the JSON object."
    raise RuntimeError(f"{agent}: no valid JSON after 2 tries\n{r.stdout}")
