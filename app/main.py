from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.web.routes import router as web_router
from config.settings import load_settings
from scripts.run_daily_job import run_daily_job
from scripts.run_news_radar_job import run_news_radar_job
from scripts.run_news_summary_job import run_news_summary_job


scheduler = BackgroundScheduler(timezone="Asia/Shanghai")


def _ensure_scheduler() -> None:
    settings = load_settings()
    hour_str, minute_str = settings.daily_push_time.split(":")
    daily_job_id = "daily_recommendation_push"
    if scheduler.get_job(daily_job_id) is None:
        scheduler.add_job(
            run_daily_job,
            CronTrigger(hour=int(hour_str), minute=int(minute_str)),
            id=daily_job_id,
            replace_existing=True,
        )
    if getattr(settings, "news_radar_enabled", True):
        news_job_id = "news_radar_poll"
        if scheduler.get_job(news_job_id) is None:
            scheduler.add_job(
                run_news_radar_job,
                IntervalTrigger(minutes=int(getattr(settings, "news_radar_poll_interval_minutes", 3))),
                id=news_job_id,
                replace_existing=True,
            )
    elif scheduler.get_job("news_radar_poll") is not None:
        scheduler.remove_job("news_radar_poll")

    pre_open_hour, pre_open_minute = settings.news_summary_pre_open_time.split(":")
    pre_open_job_id = "news_radar_summary_pre_open"
    if scheduler.get_job(pre_open_job_id) is None:
        scheduler.add_job(
            run_news_summary_job,
            CronTrigger(
                hour=int(pre_open_hour),
                minute=int(pre_open_minute),
                timezone="Asia/Shanghai",
            ),
            args=["pre_open"],
            id=pre_open_job_id,
            replace_existing=True,
        )

    post_close_hour, post_close_minute = settings.news_summary_post_close_time.split(":")
    post_close_job_id = "news_radar_summary_post_close"
    if scheduler.get_job(post_close_job_id) is None:
        scheduler.add_job(
            run_news_summary_job,
            CronTrigger(
                hour=int(post_close_hour),
                minute=int(post_close_minute),
                timezone="Asia/Shanghai",
            ),
            args=["post_close"],
            id=post_close_job_id,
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
