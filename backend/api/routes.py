"""REST, SSE streaming, and CSV export API routes."""

from __future__ import annotations

import asyncio
import csv
import io
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from google.genai import errors as genai_errors

from backend.pipeline.crawler import build_http_client
from backend.pipeline.decision import (
    DecisionServiceUnavailableError,
    compare_suppliers,
    generate_rfq,
)
from backend.schemas import (
    CompareRequest,
    CompareResponse,
    ProgressEvent,
    RfqRequest,
    RfqResponse,
    SearchCreateRequest,
    SearchDetailResponse,
    SearchSummaryResponse,
    SupplierCard,
    SupplierPatchRequest,
)

router = APIRouter()


def _track_task(request: Request, coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    tasks: set[asyncio.Task] = request.app.state.tasks
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return task


@router.get("/healthz", tags=["System"])
async def healthz(request: Request) -> dict:
    """Service health, API version, and integration summary (no secrets)."""
    settings = request.app.state.settings
    has_gemini = bool(settings.gemini_api_key.strip())
    return {
        "status": "ok",
        "version": request.app.version,
        "dadata_configured": bool(settings.dadata_api_key.strip()),
        "gemini_configured": has_gemini,
        "maps_configured": has_gemini,
        "b2b_configured": has_gemini,
        "sensor_configured": bool(settings.sensor_readonly_database_url.strip()),
        "twogis_configured": bool(settings.twogis_api_key.strip()),
        "models": {
            "discovery": settings.gemini_discovery_model,
            "extract": settings.gemini_extract_model,
            "decision": settings.gemini_decision_model,
        },
    }


@router.get("/api/cities/suggest", tags=["System"])
async def suggest_cities(
    request: Request, q: str = Query("", min_length=0, max_length=80)
) -> dict[str, list[dict[str, str]]]:
    """Autocomplete Russian cities using configured DaData FIAS API."""
    query = q.strip()
    if len(query) < 2:
        return {"cities": []}

    cache: dict[str, list[dict[str, str]]] = getattr(
        request.app.state, "city_suggest_cache", {}
    )
    request.app.state.city_suggest_cache = cache
    key = query.lower()
    if key in cache:
        return {"cities": cache[key]}

    enricher = request.app.state.dadata_enricher
    if not enricher.enabled:
        return {"cities": []}

    async with build_http_client(timeout=6.0) as client:
        cities = await enricher.suggest_cities(client, query)

    if len(cache) >= 200:
        cache.clear()
    cache[key] = cities
    return {"cities": cities}


@router.post(
    "/api/searches",
    response_model=SearchDetailResponse | SearchSummaryResponse,
    tags=["Searches"],
)
async def create_search(payload: SearchCreateRequest, request: Request):
    """Create and run a supplier search (either async with SSE or synchronous)."""
    db = request.app.state.db
    orchestrator = request.app.state.orchestrator
    user_id = request.state.user["id"]

    if payload.sync is False:
        active = await db.count_active_searches(user_id)
        if active >= request.app.state.max_concurrent_searches:
            raise HTTPException(
                status_code=429,
                detail="Уже выполняется максимум поисков. Дождитесь завершения текущих.",
            )

    sources = list(dict.fromkeys(payload.sources or ["web"]))
    search_id = await db.create_search(
        category=payload.category.strip(),
        city=payload.city.strip(),
        requirements=[r.strip() for r in payload.requirements if r.strip()],
        sources=sources,
        user_id=user_id,
    )

    if payload.sync:
        await orchestrator.run_search(
            search_id=search_id,
            category=payload.category.strip(),
            city=payload.city.strip(),
            requirements=[r.strip() for r in payload.requirements if r.strip()],
            sources=sources,
        )
        detail = await db.get_search(search_id, user_id=user_id)
        if not detail:
            raise HTTPException(status_code=500, detail="Search disappeared after run")
        return detail

    _track_task(
        request,
        orchestrator.run_search(
            search_id=search_id,
            category=payload.category.strip(),
            city=payload.city.strip(),
            requirements=[r.strip() for r in payload.requirements if r.strip()],
            sources=sources,
        ),
    )
    detail = await db.get_search(search_id, user_id=user_id)
    if not detail:
        raise HTTPException(status_code=500, detail="Search disappeared after creation")
    return SearchSummaryResponse(
        id=detail.id,
        category=detail.category,
        city=detail.city,
        requirements=detail.requirements,
        sources=detail.sources,
        status=detail.status,
        error_message=detail.error_message,
        stats=detail.stats,
        suppliers_count=0,
        top_score=None,
        is_preset=detail.is_preset,
        created_at=detail.created_at,
        completed_at=detail.completed_at,
    )


@router.get("/api/searches", response_model=list[SearchSummaryResponse], tags=["Searches"])
async def list_searches(request: Request, limit: int = 30) -> list[SearchSummaryResponse]:
    """List saved and recent supplier searches belonging to the signed-in account."""
    db = request.app.state.db
    user_id = request.state.user["id"]
    return await db.list_searches(user_id=user_id, limit=min(max(limit, 1), 100))


@router.get("/api/searches/{search_id}", response_model=SearchDetailResponse, tags=["Searches"])
async def get_search(search_id: str, request: Request) -> SearchDetailResponse:
    """Fetch full details and ranked suppliers for one search."""
    db = request.app.state.db
    user_id = request.state.user["id"]
    detail = await db.get_search(search_id, user_id=user_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Search not found")
    return detail


@router.get("/api/searches/{search_id}/stream", tags=["Searches"])
async def stream_search_progress(search_id: str, request: Request) -> StreamingResponse:
    """Stream real-time SSE progress events for a running or completed search."""
    db = request.app.state.db
    bus = request.app.state.progress_bus
    user_id = request.state.user["id"]

    detail = await db.get_search(search_id, user_id=user_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Search not found")

    history, queue = bus.subscribe(search_id)

    async def event_generator() -> AsyncGenerator[str]:
        try:
            terminal_seen = False
            for ev in history:
                yield f"event: {ev.event}\ndata: {ev.model_dump_json()}\n\n"
                if ev.event in ("complete", "error"):
                    terminal_seen = True

            if terminal_seen:
                return

            latest = await db.get_search(search_id)
            if latest and latest.status in ("completed", "failed"):
                ev_type = "complete" if latest.status == "completed" else "error"
                msg = (
                    f"Поиск завершён ({len(latest.suppliers)} поставщиков)"
                    if latest.status == "completed"
                    else (latest.error_message or "Поиск завершился ошибкой")
                )
                synthetic = ProgressEvent(
                    event=ev_type,  # type: ignore[arg-type]
                    search_id=search_id,
                    message=msg,
                    data={"stats": latest.stats},
                    timestamp=datetime.now(UTC),
                )
                yield f"event: {synthetic.event}\ndata: {synthetic.model_dump_json()}\n\n"
                return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": ping\n\n"
                    continue
                if ev is None:
                    break
                yield f"event: {ev.event}\ndata: {ev.model_dump_json()}\n\n"
                if ev.event in ("complete", "error"):
                    break
        finally:
            bus.unsubscribe(search_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/api/searches/{search_id}/refresh", response_model=SearchSummaryResponse, tags=["Searches"]
)
async def refresh_search(search_id: str, request: Request) -> SearchSummaryResponse:
    """Clear cached cards for a search and re-run discovery + enrichment."""
    db = request.app.state.db
    orchestrator = request.app.state.orchestrator
    user_id = request.state.user["id"]
    existing = await db.get_search(search_id, user_id=user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Search not found")

    active = await db.count_active_searches(user_id)
    if active >= request.app.state.max_concurrent_searches:
        raise HTTPException(
            status_code=429,
            detail="Уже выполняется максимум поисков. Дождитесь завершения текущих.",
        )

    await db.reset_search_for_refresh(search_id, user_id=user_id)
    _track_task(
        request,
        orchestrator.run_search(
            search_id=search_id,
            category=existing.category,
            city=existing.city,
            requirements=existing.requirements,
            sources=existing.sources,
        ),
    )
    updated = await db.get_search(search_id, user_id=user_id)
    if not updated:
        raise HTTPException(status_code=500, detail="Search disappeared after refresh")
    return SearchSummaryResponse(
        id=updated.id,
        category=updated.category,
        city=updated.city,
        requirements=updated.requirements,
        sources=updated.sources,
        status=updated.status,
        error_message=updated.error_message,
        stats=updated.stats,
        suppliers_count=0,
        top_score=None,
        is_preset=updated.is_preset,
        created_at=updated.created_at,
        completed_at=updated.completed_at,
    )


CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: str) -> str:
    """Neutralize Excel/Sheets formula injection in web-sourced free-text cells."""
    text = str(value)
    if text.startswith(CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


@router.get("/api/searches/{search_id}/export.csv", tags=["Searches"])
async def export_search_csv(search_id: str, request: Request) -> Response:
    """Export all suppliers from a search as UTF-8-SIG CSV for Excel."""
    db = request.app.state.db
    user_id = request.state.user["id"]
    detail = await db.get_search(search_id, user_id=user_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Search not found")

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Компания",
            "Оценка",
            "Статус работы",
            "Источник",
            "URL",
            "Регионы",
            "Телефоны",
            "Email",
            "Мессенджеры",
            "Мин. заказ (MOQ)",
            "Цена",
            "Доставка",
            "Сертификаты / комплаенс",
            "ИНН",
            "Статус ЕГРЮЛ (DaData)",
            "Лет на рынке",
            "Рейтинг",
            "Адрес",
            "Заметки",
        ]
    )
    for s in detail.suppliers:
        writer.writerow(
            [
                _csv_safe(s.company_name),
                s.score,
                s.status,
                s.source_label,
                s.source_url,
                ", ".join(s.city_or_regions),
                ", ".join(s.phones),
                ", ".join(s.emails),
                ", ".join(s.messengers),
                _csv_safe(s.min_order or ""),
                _csv_safe(s.price_info or ""),
                _csv_safe(s.delivery_terms or ""),
                _csv_safe(", ".join(s.certificates_and_compliance)),
                s.inn or "",
                s.dadata.status if s.dadata else "",
                s.dadata.age_years if s.dadata and s.dadata.age_years is not None else "",
                f"{s.rating:.1f}" if s.rating is not None else "",
                s.address or "",
                _csv_safe(s.notes),
            ]
        )

    csv_bytes = buf.getvalue().encode("utf-8-sig")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="suppliers_{search_id}.csv"',
        },
    )


@router.get("/api/suppliers/{supplier_id}", response_model=SupplierCard, tags=["Suppliers"])
async def get_supplier(supplier_id: str, request: Request) -> SupplierCard:
    """Get a single supplier card."""
    db = request.app.state.db
    user_id = request.state.user["id"]
    card = await db.get_supplier(supplier_id, user_id=user_id)
    if not card:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return card


@router.patch("/api/suppliers/{supplier_id}", response_model=SupplierCard, tags=["Suppliers"])
async def patch_supplier(
    supplier_id: str, payload: SupplierPatchRequest, request: Request
) -> SupplierCard:
    """Update supplier buyer workflow status and/or personal notes."""
    db = request.app.state.db
    user_id = request.state.user["id"]
    updated = await db.patch_supplier_meta(
        supplier_id=supplier_id,
        status=payload.status,
        notes=payload.notes,
        user_id=user_id,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return updated


@router.post(
    "/api/suppliers/{supplier_id}/refresh", response_model=SupplierCard, tags=["Suppliers"]
)
async def refresh_supplier(supplier_id: str, request: Request) -> SupplierCard:
    """Re-crawl, re-verify, and re-score one supplier card."""
    db = request.app.state.db
    orchestrator = request.app.state.orchestrator
    user_id = request.state.user["id"]
    if not await db.get_supplier(supplier_id, user_id=user_id):
        raise HTTPException(status_code=404, detail="Supplier not found")
    updated = await orchestrator.refresh_supplier(supplier_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return updated


@router.post(
    "/api/suppliers/{supplier_id}/reviews", response_model=SupplierCard, tags=["Suppliers"]
)
async def check_supplier_reviews(supplier_id: str, request: Request) -> SupplierCard:
    """Collect grounded public reviews for a supplier, update score, and persist."""
    db = request.app.state.db
    orchestrator = request.app.state.orchestrator
    user_id = request.state.user["id"]
    if not await db.get_supplier(supplier_id, user_id=user_id):
        raise HTTPException(status_code=404, detail="Supplier not found")
    try:
        updated = await orchestrator.check_supplier_reviews(supplier_id)
    except (DecisionServiceUnavailableError, genai_errors.APIError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Сервис поиска отзывов временно перегружен (503). Повторите через пару секунд.",
        ) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return updated


@router.post("/api/suppliers/{supplier_id}/rfq", response_model=RfqResponse, tags=["Decision"])
async def draft_supplier_rfq(
    supplier_id: str, payload: RfqRequest, request: Request
) -> RfqResponse:
    """Draft a tailored RFQ outreach message asking only for missing fields."""
    db = request.app.state.db
    settings = request.app.state.settings
    genai_client = request.app.state.genai_client
    user_id = request.state.user["id"]

    card = await db.get_supplier(supplier_id, user_id=user_id)
    if not card:
        raise HTTPException(status_code=404, detail="Supplier not found")
    search = await db.get_search(card.search_id, user_id=user_id)
    if not search:
        raise HTTPException(status_code=404, detail="Parent search not found")

    try:
        return await generate_rfq(
            genai_client=genai_client,
            model=settings.gemini_decision_model,
            supplier=card,
            category=search.category,
            city=search.city,
            channel=payload.channel,
            custom_requirements=payload.custom_requirements or search.requirements,
            company_name=payload.company_name,
            volume_and_frequency=payload.volume_and_frequency,
            delivery_address=payload.delivery_address,
        )
    except (DecisionServiceUnavailableError, genai_errors.APIError) as exc:
        raise HTTPException(
            status_code=503,
            detail="ИИ-сервис временно перегружен (503). Нажмите «Повторить» через пару секунд.",
        ) from exc


@router.post("/api/compare", response_model=CompareResponse, tags=["Decision"])
async def compare_selected_suppliers(
    payload: CompareRequest, request: Request
) -> CompareResponse:
    """Compare 2 to 4 suppliers side-by-side and save an AI recommendation verdict."""
    db = request.app.state.db
    settings = request.app.state.settings
    genai_client = request.app.state.genai_client
    user_id = request.state.user["id"]

    unique_ids = list(dict.fromkeys(payload.supplier_ids))
    if len(unique_ids) < 2 or len(unique_ids) > 4:
        raise HTTPException(status_code=400, detail="Select 2 to 4 distinct suppliers")

    cards: list[SupplierCard] = []
    for sid in unique_ids:
        card = await db.get_supplier(sid, user_id=user_id)
        if not card:
            raise HTTPException(status_code=404, detail=f"Supplier {sid} not found")
        cards.append(card)

    search_ids = {c.search_id for c in cards}
    if len(search_ids) != 1:
        raise HTTPException(
            status_code=400, detail="All compared suppliers must belong to the same search"
        )
    search_id = cards[0].search_id
    search = await db.get_search(search_id, user_id=user_id)
    if not search:
        raise HTTPException(status_code=404, detail="Search not found")

    try:
        result = await compare_suppliers(
            genai_client=genai_client,
            model=settings.gemini_decision_model,
            search_id=search_id,
            suppliers=cards,
            category=search.category,
            city=search.city,
            requirements=search.requirements,
        )
    except (DecisionServiceUnavailableError, genai_errors.APIError) as exc:
        raise HTTPException(
            status_code=503,
            detail="ИИ-сервис временно перегружен (503). Нажмите «Повторить» через пару секунд.",
        ) from exc
    await db.save_comparison(result)
    return result
