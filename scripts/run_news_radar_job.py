from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import load_settings
from engine.news_radar.service import run_news_radar_cycle
from integrations.feishu.client import FeishuClient


def run_news_radar_job() -> dict:
    settings = load_settings()
    with httpx.Client() as http_client:
        result = run_news_radar_cycle(
            settings,
            http_client=http_client,
            feishu_client=FeishuClient(settings.feishu_webhook),
        )
    return {
        "run_id": result.run_id,
        "run_status": result.run_status,
        "fetched_source_count": result.fetched_source_count,
        "error_count": result.error_count,
        "new_item_count": result.new_item_count,
        "new_cluster_count": result.new_cluster_count,
        "push_count": result.push_count,
    }


if __name__ == "__main__":
    print(json.dumps(run_news_radar_job(), ensure_ascii=False, indent=2))
