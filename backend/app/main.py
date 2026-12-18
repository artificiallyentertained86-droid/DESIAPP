"""FastAPI entry point: `uvicorn app.main:app`."""

from fastapi import FastAPI
from starlette.middleware.gzip import GZipMiddleware

from app import __version__
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers


def create_app() -> FastAPI:
    settings = get_settings()  # fails fast on unsafe production settings
    app = FastAPI(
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
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
