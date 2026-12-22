"""FastAPI entry point: `uvicorn app.main:app`."""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware

from app import __version__
from app.admin.review import router as review_router
from app.admin.routes import router as admin_router
from app.api.v1.router import api_router
from app.core import security
from app.core.config import get_settings
from app.core.errors import register_error_handlers

log = logging.getLogger(__name__)


async def _purge_forever(hours: float) -> None:
    """Delete old photos, codes and tokens every few hours (D7.6)."""
    from app.jobs.purge import run_once

    while True:
        try:
            await run_in_threadpool(run_once)
        except Exception:  # noqa: BLE001
            log.exception("purge failed; will try again")
        await asyncio.sleep(hours * 3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    task = None
    if settings.purge_interval_hours > 0 and settings.app_env != "test":
        task = asyncio.create_task(_purge_forever(settings.purge_interval_hours))
    yield
    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    settings = get_settings()  # fails fast on unsafe production settings
    app = FastAPI(
        lifespan=lifespan,
        title="DesiPlate API",
        version=__version__,
        description=(
            "Backend for DesiPlate, a meal-photo nutrition guide for people with diabetes in "
            "Pakistan. Nutrition guidance and logging only: no dosing, medication advice or "
            "diagnosis."
        ),
        docs_url=None if settings.app_env == "production" else "/docs",
        redoc_url=None,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)  # small answers on slow networks
    security.install(app)
    register_error_handlers(app)
    app.include_router(api_router)
    app.include_router(admin_router)  # the dietitian's page (D7.11)
    app.include_router(review_router)  # reports and pilot measures (D8.13, D8.14)
    return app


app = create_app()
