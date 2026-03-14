from __future__ import annotations

from typing import Iterable

import requests


class FeishuClient:
    def __init__(self, webhook: str):
        self.webhook = webhook.strip()

    def send_text(self, text: str) -> bool:
        if not self.webhook:
            return False
        response = requests.post(
            self.webhook,
            json={"msg_type": "text", "content": {"text": text}},
            timeout=10,
            headers={"Content-Type": "application/json"},
        )
        return response.status_code == 200

    def send_batches(self, batches: Iterable[str]) -> int:
        count = 0
        for batch in batches:
            if self.send_text(batch):
                count += 1
        return count
