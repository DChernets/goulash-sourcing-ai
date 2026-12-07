"""FastAPI application factory, lifespan wiring, and static SPA serving."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai

from backend.api.routes import router
from backend.config import Settings, build_genai_client
from backend.connectors.sensor_telegram import SensorTelegramConnector
from backend.connectors.twogis import TwoGisConnector
from backend.enrichment.dadata import DaDataEnricher
from backend.pipeline.orchestrator import ProgressBus, SearchOrchestrator
from backend.storage.db import Database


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
        yield
        for task in list(app.state.tasks):
            task.cancel()

    app = FastAPI(
        title="Goulash Supplier Sourcing API",
        version="0.1.0",
        description="AI discovery, verification, and decision support for HoReCa/food suppliers.",
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.db = db
    app.state.progress_bus = progress_bus
    app.state.genai_client = client
    app.state.dadata_enricher = enricher
    app.state.orchestrator = orchestrator
    app.state.tasks = set()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
            candidate = dist_dir / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            if index_file.is_file():
                return FileResponse(index_file)
            raise HTTPException(status_code=404, detail="Frontend build missing")

    return app


app = create_app()
