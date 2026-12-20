"""
ErgoAI API.

    cd backend
    uvicorn app.main:app --reload

Middleware order matters: the LAST one added is the OUTERMOST. Requests
pass RequestContext -> OriginCheck -> BodySizeLimit -> routes.
"""

import logging

from fastapi import APIRouter, FastAPI

from app.config import get_settings
from app.errors import install_error_handlers
from app.middleware import BodySizeLimit, OriginCheck, RequestContext
from app.routers import ai, analytics, auth, health, monitoring, setups

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()  # fails fast with a clear message if .env is incomplete
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    app = FastAPI(
        title="ErgoAI Posture API",
        version="2.0.0",
        # Interactive docs only in development; production exposes no schema browser.
        docs_url=f"{API_PREFIX}/docs" if settings.is_development else None,
        openapi_url=f"{API_PREFIX}/openapi.json" if settings.is_development else None,
        redoc_url=None,
    )

    install_error_handlers(app)

    api = APIRouter(prefix=API_PREFIX)
    for module in (health, auth, setups, monitoring, analytics, ai):
        api.include_router(module.router)
    app.include_router(api)

    app.add_middleware(BodySizeLimit, max_bytes=settings.max_body_bytes)
    app.add_middleware(OriginCheck, allowed_origins=settings.allowed_origins)
    app.add_middleware(RequestContext)
    return app


app = create_app()
