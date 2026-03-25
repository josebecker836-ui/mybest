from __future__ import annotations


def test_build_news_summary_card_renders_conclusion_events_and_stock_spotlight():
    from integrations.feishu.news_summary_cards import build_news_summary_card

    payload = {
        "summary_date": "20260325",
        "title": "新闻雷达盘后复盘",
        "conclusion": "当天命中 2 个重点事件，其中标红 1 个、重要 1 个；核心个股先看 宁德时代、平安银行",
        "events": [
            {
                "title": "宁德时代产线事故持续发酵",
                "level_label": "标红",
                "tag": "升级至标红",
                "time_window": "10:00 -> 12:30",
                "reason_label": "风险等级升级，已立即推送",
                "source_summary": "3个来源 / 4条报道",
                "source_names": "快讯A、证券时报、证监会",
                "core_stock_lines": ["宁德时代 买入 #1"],
                "latest_url": "https://example.com/event/1",
            }
        ],
        "stock_spotlight": [
            {"stock_name": "宁德时代", "line": "宁德时代 · 2个事件 · 最高标红"},
            {"stock_name": "平安银行", "line": "平安银行 · 1个事件 · 最高重要"},
        ],
    }

    card = build_news_summary_card(payload)

    assert card["msg_type"] == "interactive"
    assert card["card"]["header"]["title"]["content"] == "新闻雷达盘后复盘 | 2026-03-25"
    rendered_text = "\n".join(
        element.get("content", "")
        for element in card["card"]["elements"]
        if isinstance(element, dict)
    )
    assert "结论摘要" in rendered_text
    assert "宁德时代产线事故持续发酵" in rendered_text
    assert "宁德时代 · 2个事件 · 最高标红" in rendered_text


def test_feishu_client_send_card_requires_http_200_and_code_zero(monkeypatch):
    from integrations.feishu.client import FeishuClient

    class FakeResponse:
        def __init__(self, status_code: int, payload: dict[str, object]):
            self.status_code = status_code
            self._payload = payload

        def json(self) -> dict[str, object]:
            return self._payload

    responses = iter(
        [
            FakeResponse(200, {"code": 0}),
            FakeResponse(200, {"code": 1}),
            FakeResponse(500, {"code": 0}),
        ]
    )

    def fake_post(*args, **kwargs):
        return next(responses)

    monkeypatch.setattr("integrations.feishu.client.requests.post", fake_post)

    client = FeishuClient("https://example.com/webhook")

    assert client.send_card({"header": {"title": {"content": "ok"}}}) is True
    assert client.send_card({"header": {"title": {"content": "bad-code"}}}) is False
    assert client.send_card({"header": {"title": {"content": "bad-status"}}}) is False
