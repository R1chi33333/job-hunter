"""
Shared utility: calls the `claude` CLI (Claude Code) via subprocess.
No API key needed — uses your existing Claude Code subscription.
"""

import json
import re
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent


def call_claude(prompt: str, max_retries: int = 2) -> str:
    """
    Calls `claude -p <prompt>` and returns stdout text.
    The claude CLI must be in PATH (it is when using Claude Code in VS Code terminal).
    """
    for attempt in range(max_retries + 1):
        result = subprocess.run(
            ["claude", "-p", prompt],
            capture_output=True,
            text=True,
            cwd=str(PROJECT_ROOT),
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        if attempt < max_retries:
            import time; time.sleep(2)

    raise RuntimeError(
        f"claude CLI failed (exit {result.returncode}):\n{result.stderr[:400]}"
    )


def extract_json(text: str) -> dict:
    """
    Robustly extract JSON from claude's response.
    Handles markdown fences, leading text, trailing commentary.
    """
    # Strip markdown code fences
    if "```" in text:
        parts = re.split(r"```(?:json)?", text)
        for part in parts[1:]:
            candidate = part.split("```")[0].strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue

    # Try to find a JSON object directly
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    # Last resort: try the whole text
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        raise ValueError(f"Could not extract JSON from response:\n{text[:300]}")
