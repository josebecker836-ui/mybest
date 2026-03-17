from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.api.routes import router as api_router
from app.web.routes import router as web_router
from config.settings import PROJECT_ROOT, load_settings
from scripts.run_daily_job import run_market_update_job, run_push_job, run_strategy_scan_job
from scripts.run_weekly_strategy_evaluation import run_weekly_strategy_evaluation


def _register_cron_job(
    scheduler: BackgroundScheduler,
    *,
    job_id: str,
    schedule_time: str,
    func,
    day_of_week: str | None = None,
) -> None:
    hour_str, minute_str = schedule_time.split(":")
    if scheduler.get_job(job_id) is not None:
        return
    trigger_kwargs = {
        "hour": int(hour_str),
        "minute": int(minute_str),
    }
    if day_of_week:
        trigger_kwargs["day_of_week"] = day_of_week
    scheduler.add_job(
        func,
        CronTrigger(**trigger_kwargs),
        id=job_id,
        replace_existing=True,
    )


def _ensure_scheduler(scheduler: BackgroundScheduler) -> None:
    settings = load_settings()
    _register_cron_job(
        scheduler,
        job_id="market_data_update",
        schedule_time=settings.market_update_time,
        func=run_market_update_job,
    )
    _register_cron_job(
        scheduler,
        job_id="daily_strategy_scan",
        schedule_time=settings.strategy_scan_time,
        func=run_strategy_scan_job,
    )
    _register_cron_job(
        scheduler,
        job_id="daily_recommendation_push",
        schedule_time=settings.daily_push_time,
        func=run_push_job,
    )
    _register_cron_job(
        scheduler,
        job_id="weekly_strategy_evaluation",
        schedule_time=settings.strategy_evaluation_time,
        day_of_week=settings.strategy_evaluation_day,
        func=run_weekly_strategy_evaluation,
    )
    if not scheduler.running:
        scheduler.start()


def create_app() -> FastAPI:
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        _ensure_scheduler(scheduler)
        try:
            yield
        finally:
            if scheduler.running:
                scheduler.shutdown(wait=False)

    app = FastAPI(title="A-Share Daily Recommendation Web", lifespan=lifespan)
    app.include_router(api_router)
    app.include_router(web_router)
    app.mount("/static", StaticFiles(directory=str(PROJECT_ROOT / "app" / "static")), name="static")

    return app


app = create_app()
