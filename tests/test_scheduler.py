from __future__ import annotations

from types import SimpleNamespace


def test_ensure_scheduler_registers_update_scan_and_push_jobs(monkeypatch):
    import app.main as main_module

    added_jobs: list[tuple[str, object, str]] = []

    class FakeScheduler:
        def __init__(self) -> None:
            self.jobs: dict[str, object] = {}
            self.running = False

        def get_job(self, job_id: str):
            return self.jobs.get(job_id)

        def add_job(self, func, trigger, id, replace_existing):
            added_jobs.append((id, trigger, func.__name__))
            self.jobs[id] = trigger

        def start(self) -> None:
            self.running = True

    monkeypatch.setattr(
        main_module,
        "load_settings",
        lambda: SimpleNamespace(
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
            strategy_evaluation_day="sun",
            strategy_evaluation_time="18:00",
        ),
    )
    monkeypatch.setattr(
        main_module,
        "CronTrigger",
        lambda **kwargs: kwargs,
    )

    scheduler = FakeScheduler()
    main_module._ensure_scheduler(scheduler)

    assert added_jobs == [
        (
            "market_data_update",
            {"hour": 7, "minute": 40},
            "run_market_update_job",
        ),
        (
            "daily_strategy_scan",
            {"hour": 7, "minute": 50},
            "run_strategy_scan_job",
        ),
        (
            "daily_recommendation_push",
            {"hour": 8, "minute": 0},
            "run_push_job",
        ),
        (
            "weekly_strategy_evaluation",
            {"day_of_week": "sun", "hour": 18, "minute": 0},
            "run_weekly_strategy_evaluation",
        ),
    ]
    assert scheduler.running is True
