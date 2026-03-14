from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def run_market_update(copied_script_path: str | Path) -> tuple[bool, str]:
    script = Path(copied_script_path)
    if not script.exists():
        return False, f"missing update script: {script}"
    market_dir = script.resolve().parents[2] / "data" / "market"
    market_dir.mkdir(parents=True, exist_ok=True)
    try:
        completed = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            timeout=900,
            cwd=str(market_dir),
            encoding="utf-8",
            errors="ignore",
        )
    except Exception as exc:
        return False, repr(exc)
    if completed.returncode != 0:
        return False, completed.stderr or completed.stdout
    return True, completed.stdout
