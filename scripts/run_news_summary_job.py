from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import load_settings


def run_news_summary_job(summary_type: str) -> dict:
    normalized = summary_type.strip().lower()
    if normalized not in {"pre_open", "post_close"}:
        raise ValueError(f"unsupported summary type: {summary_type}")
    from engine.news_radar.summary_service import run_news_summary

    settings = load_settings()
    return run_news_summary(settings, summary_type=normalized)


if __name__ == "__main__":
    summary_type = sys.argv[1] if len(sys.argv) > 1 else "pre_open"
    print(json.dumps(run_news_summary_job(summary_type), ensure_ascii=False, indent=2))
