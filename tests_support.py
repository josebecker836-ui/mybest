from __future__ import annotations

import asyncio
from typing import Any

import httpx
from fastapi import FastAPI


def request(app: FastAPI, method: str, path: str, **kwargs: Any) -> httpx.Response:
    async def _request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


def get(app: FastAPI, path: str, **kwargs: Any) -> httpx.Response:
    return request(app, "GET", path, **kwargs)


def post(app: FastAPI, path: str, **kwargs: Any) -> httpx.Response:
    return request(app, "POST", path, **kwargs)
