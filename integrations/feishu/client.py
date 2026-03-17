from __future__ import annotations

from typing import Any, Iterable

import requests


class FeishuClient:
    def __init__(self, webhook: str):
        self.webhook = webhook.strip()

    def send_text(self, text: str) -> bool:
        return _post_message(self.webhook, text)["success"]

    def send_batches(self, batches: Iterable[str | dict[str, Any]]) -> list[dict[str, Any]]:
        return send_batches(webhook_url=self.webhook, messages=list(batches))


def send_batches(
    *,
    webhook_url: str,
    messages: list[str | dict[str, Any]],
) -> list[dict[str, Any]]:
    normalized_webhook = str(webhook_url or "").strip()
    results: list[dict[str, Any]] = []
    for sequence_no, message in enumerate(messages, start=1):
        payload = _normalize_message(message, sequence_no)
        response = _post_message(normalized_webhook, payload["content"])
        results.append(
            {
                "sequence_no": sequence_no,
                "batch_no": payload["batch_no"],
                "message_kind": payload["message_kind"],
                "success": response["success"],
                "error_message": response["error_message"],
            }
        )
    return results


def _normalize_message(message: str | dict[str, Any], sequence_no: int) -> dict[str, Any]:
    if isinstance(message, dict):
        return {
            "message_kind": str(message.get("message_kind") or "detail"),
            "batch_no": int(message.get("batch_no") if message.get("batch_no") is not None else sequence_no),
            "content": str(message.get("content") or ""),
        }
    return {"message_kind": "detail", "batch_no": sequence_no, "content": str(message)}


def _post_message(webhook_url: str, text: str) -> dict[str, Any]:
    if not webhook_url:
        return {"success": False, "error_message": "missing webhook url"}

    error_message = ""
    response = requests.post(
        webhook_url,
        json={"msg_type": "text", "content": {"text": text}},
        timeout=10,
        headers={"Content-Type": "application/json"},
    )
    response_payload: dict[str, Any] = {}
    try:
        response_payload = response.json()
    except ValueError:
        response_payload = {}

    status_code = int(response_payload.get("StatusCode") or 0)
    if response.status_code == 200 and status_code == 0:
        return {"success": True, "error_message": ""}

    if response.status_code != 200:
        error_message = f"http {response.status_code}"
    else:
        error_message = str(
            response_payload.get("StatusMessage")
            or response_payload.get("msg")
            or response_payload
            or "unknown feishu error"
        )
    return {"success": False, "error_message": error_message}
