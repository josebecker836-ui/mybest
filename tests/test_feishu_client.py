from __future__ import annotations


class _DummyResponse:
    def __init__(self, *, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def test_send_batches_returns_result_per_message(monkeypatch):
    from integrations.feishu.client import FeishuClient

    responses = [
        _DummyResponse(status_code=200, payload={"StatusCode": 0}),
        _DummyResponse(
            status_code=200,
            payload={"StatusCode": 99991663, "StatusMessage": "rate limited"},
        ),
    ]
    payloads: list[dict] = []

    def fake_post(url: str, *, json: dict, timeout: int, headers: dict):
        assert url == "https://example.test/hook"
        payloads.append(json)
        return responses.pop(0)

    monkeypatch.setattr("integrations.feishu.client.requests.post", fake_post)

    client = FeishuClient("https://example.test/hook")
    results = client.send_batches(
        [
            {"message_kind": "overview", "batch_no": 0, "content": "overview text"},
            {"message_kind": "detail", "batch_no": 1, "content": "detail text"},
        ]
    )

    assert [item["message_kind"] for item in results] == ["overview", "detail"]
    assert [item["batch_no"] for item in results] == [0, 1]
    assert results[0]["success"] is True
    assert results[1]["success"] is False
    assert "rate limited" in results[1]["error_message"]
    assert payloads[0]["content"]["text"] == "overview text"
    assert payloads[1]["content"]["text"] == "detail text"
