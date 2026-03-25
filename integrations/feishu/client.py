from __future__ import annotations

from typing import Any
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

    def send_card(self, card: dict[str, Any]) -> bool:
        if not self.webhook:
            return False
        payload = card
        if card.get("msg_type") != "interactive" or "card" not in card:
            payload = {"msg_type": "interactive", "card": card}
        response = requests.post(
            self.webhook,
            json=payload,
            timeout=10,
            headers={"Content-Type": "application/json"},
        )
        if response.status_code != 200:
            return False
        try:
            payload = response.json()
        except ValueError:
            return False
        return int(payload.get("code", -1)) == 0

    def send_batches(self, batches: Iterable[str]) -> int:
        count = 0
        for batch in batches:
            if self.send_text(batch):
                count += 1
        return count
