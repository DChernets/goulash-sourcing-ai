"""FastAPI application factory, lifespan wiring, and static SPA serving."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google import genai

from backend.api.auth_routes import auth_router
from backend.api.routes import router
from backend.auth import (
    SESSION_COOKIE,
    LoginThrottle,
    hash_password,
    same_origin_ok,
    token_hash,
)
from backend.config import Settings, build_genai_client
from backend.connectors.sensor_telegram import SensorTelegramConnector
from backend.connectors.twogis import TwoGisConnector
from backend.enrichment.dadata import DaDataEnricher
from backend.pipeline.orchestrator import ProgressBus, SearchOrchestrator
from backend.storage.db import Database

logger = logging.getLogger("goulash")

MAX_CONCURRENT_SEARCHES_PER_USER = 2

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def create_app(
    settings: Settings | None = None,
    genai_client: genai.Client | None = None,
    dadata_enricher: DaDataEnricher | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or Settings()
    db = Database(cfg.resolved_db_path(), stale_after_days=cfg.stale_after_days)
    progress_bus = ProgressBus()
    client = genai_client or build_genai_client(cfg)
    enricher = dadata_enricher or DaDataEnricher(api_key=cfg.dadata_api_key)
    sensor_connector = SensorTelegramConnector(
        database_url=cfg.sensor_readonly_database_url,
        genai_client=client,
        model=cfg.gemini_extract_model,
        max_offers=cfg.max_sensor_offers,
        verify_model=cfg.gemini_decision_model,
    )
    twogis_connector = TwoGisConnector(api_key=cfg.twogis_api_key)
    orchestrator = SearchOrchestrator(
        settings=cfg,
        db=db,
        progress_bus=progress_bus,
        genai_client=client,
        dadata_enricher=enricher,
        sensor_connector=sensor_connector,
        twogis_connector=twogis_connector,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await db.init_db()
        await db.ensure_demo_user(cfg.demo_username)
        if cfg.admin_password.strip():
            await db.ensure_admin_user(
                cfg.admin_username,
                "Администратор",
                hash_password(cfg.admin_password.strip()),
            )
        yield
        for task in list(app.state.tasks):
            task.cancel()

    app = FastAPI(
        title="Goulash Supplier Sourcing API",
        version="1.0.0",
        description="AI discovery, verification, and decision support for HoReCa/food suppliers.",
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.db = db
    app.state.progress_bus = progress_bus
    app.state.genai_client = client
    app.state.dadata_enricher = enricher
    app.state.orchestrator = orchestrator
    app.state.throttle = LoginThrottle()
    app.state.tasks = set()
    app.state.max_concurrent_searches = MAX_CONCURRENT_SEARCHES_PER_USER

    public_api_paths = {
        "/healthz",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/api/auth/me",
        "/api/auth/login",
        "/api/auth/register",
        "/api/auth/demo",
        "/api/auth/logout",
    }
    unsafe_methods = {"POST", "PUT", "PATCH", "DELETE"}

    @app.middleware("http")
    async def enforce_session_auth(request: Request, call_next):
        if request.method in unsafe_methods and not same_origin_ok(request):
            return JSONResponse({"detail": "Cross-origin request rejected"}, status_code=403)

        token = request.cookies.get(SESSION_COOKIE)
        user = await db.get_session_user(token_hash(token)) if token else None
        request.state.user = user

        path = request.url.path
        if path.startswith("/api/") and path not in public_api_paths:
            if user is None:
                return JSONResponse({"detail": "Требуется авторизация"}, status_code=401)
            if path.startswith("/api/admin/") and not user["is_admin"]:
                return JSONResponse(
                    {"detail": "Доступ только для администратора"}, status_code=403
                )
        started = time.perf_counter()
        response = await call_next(request)
        logger.info(
            "%s %s -> %s (%.0f ms) user=%s",
            request.method,
            path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
            user["username"] if user else "-",
        )
        return response

    app.include_router(auth_router)
    app.include_router(router)

    dist_dir = Path(cfg.frontend_dist_dir)
    if dist_dir.is_dir():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        index_file = dist_dir / "index.html"

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith(("api/", "docs", "redoc", "openapi.json", "healthz")):
                raise HTTPException(status_code=404, detail="Not found")
            dist_root = dist_dir.resolve()
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(candidate)
            if index_file.is_file():
                return FileResponse(index_file)
            raise HTTPException(status_code=404, detail="Frontend build missing")

    return app


app = create_app()
