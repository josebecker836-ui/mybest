from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.web.routes import router as web_router


def create_app() -> FastAPI:
    app = FastAPI(title="A-Share Daily Recommendation Web")
    app.include_router(web_router)
    app.mount("/static", StaticFiles(directory="app/static"), name="static")
    return app


app = create_app()
