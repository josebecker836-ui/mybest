from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.web.routes import router as web_router
from config.settings import load_settings
from scripts.run_daily_job import run_daily_job


scheduler = BackgroundScheduler(timezone="Asia/Shanghai")


def _ensure_scheduler() -> None:
    settings = load_settings()
    hour_str, minute_str = settings.daily_push_time.split(":")
    job_id = "daily_recommendation_push"
    if scheduler.get_job(job_id) is None:
        scheduler.add_job(
            run_daily_job,
            CronTrigger(hour=int(hour_str), minute=int(minute_str)),
            id=job_id,
            replace_existing=True,
        )
    if not scheduler.running:
        scheduler.start()


def create_app() -> FastAPI:
    app = FastAPI(title="A-Share Daily Recommendation Web")
    app.include_router(web_router)
    app.mount("/static", StaticFiles(directory="app/static"), name="static")

    @app.on_event("startup")
    def _startup() -> None:
        _ensure_scheduler()

    @app.on_event("shutdown")
    def _shutdown() -> None:
        if scheduler.running:
            scheduler.shutdown(wait=False)

    return app


app = create_app()
