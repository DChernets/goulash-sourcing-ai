"""End-to-end search orchestrator with in-memory SSE pub-sub progress streaming."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import httpx
from google import genai

from backend.config import Settings
from backend.connectors.base import RawCandidate
from backend.connectors.sensor_telegram import SensorTelegramConnector
from backend.connectors.web_discovery import WebDiscoveryConnector
from backend.enrichment.dadata import DaDataEnricher
from backend.pipeline.crawler import build_http_client, crawl_supplier_site
from backend.pipeline.extractor import extract_supplier_structured
from backend.pipeline.scorer import score_supplier
from backend.pipeline.validators import deduplicate_cards, validate_and_clean_extraction
from backend.schemas import ProgressEvent, SupplierCard, SupplierType
from backend.storage.db import Database


class ProgressBus:
    """In-memory per-search event buffer and live subscriber queues for SSE."""

    def __init__(self) -> None:
        self._history: dict[str, list[ProgressEvent]] = defaultdict(list)
        self._subscribers: dict[str, list[asyncio.Queue[ProgressEvent | None]]] = defaultdict(list)

    async def publish(self, event: ProgressEvent) -> None:
        self._history[event.search_id].append(event)
        for q in list(self._subscribers.get(event.search_id, [])):
            await q.put(event)

    async def close(self, search_id: str) -> None:
        for q in list(self._subscribers.get(search_id, [])):
            await q.put(None)

    def subscribe(
        self, search_id: str
    ) -> tuple[list[ProgressEvent], asyncio.Queue[ProgressEvent | None]]:
        q: asyncio.Queue[ProgressEvent | None] = asyncio.Queue()
        self._subscribers[search_id].append(q)
        return list(self._history.get(search_id, [])), q

    def unsubscribe(self, search_id: str, q: asyncio.Queue[ProgressEvent | None]) -> None:
        subs = self._subscribers.get(search_id)
        if subs and q in subs:
            subs.remove(q)


class SearchOrchestrator:
    """Coordinates discovery connectors, crawling, extraction, validation, DaData, and scoring."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        progress_bus: ProgressBus,
        genai_client: genai.Client,
        dadata_enricher: DaDataEnricher,
        sensor_connector: SensorTelegramConnector | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.bus = progress_bus
        self.genai_client = genai_client
        self.dadata_enricher = dadata_enricher
        self.sensor_connector = sensor_connector

    async def _emit(
        self,
        search_id: str,
        event_type: str,
        message: str,
        data: dict[str, Any] | None = None,
    ) -> None:
        ev = ProgressEvent(
            event=event_type,  # type: ignore[arg-type]
            search_id=search_id,
            message=message,
            data=data or {},
            timestamp=datetime.now(UTC),
        )
        await self.bus.publish(ev)

    async def _process_candidate(
        self,
        sem: asyncio.Semaphore,
        http_client: httpx.AsyncClient,
        search_id: str,
        candidate: RawCandidate,
        category: str,
        city: str,
        requirements: list[str],
    ) -> SupplierCard | None:
        async with sem:
            await self._emit(
                search_id,
                "site_progress",
                f"Изучаем сайт {candidate.domain}...",
                {"domain": candidate.domain, "url": candidate.url},
            )
            crawl = await crawl_supplier_site(
                http_client=http_client,
                url=candidate.url,
                domain=candidate.domain,
                max_subpages=self.settings.max_subpages_per_site,
                crawl_subpages=(candidate.domain_type == "direct_site"),
            )

            if crawl.fetch_status != "ok":
                breakdown = score_supplier(
                    supplier_type="other",
                    target_city=city,
                    city_or_regions=[],
                    phones=[],
                    emails=[],
                    messengers=[],
                    delivery_terms=None,
                    min_order=None,
                    price_info=None,
                    certificates_and_compliance=[],
                    dadata=None,
                    requirements=requirements,
                )
                return SupplierCard(
                    id=uuid.uuid4().hex[:12],
                    search_id=search_id,
                    source_type=candidate.source_type,
                    source_label=candidate.source_label,
                    source_url=candidate.url,
                    domain=candidate.domain,
                    company_name=candidate.title or candidate.domain,
                    supplier_type="other",
                    product_assortment_summary=crawl.error_detail or crawl.fetch_status,
                    score=breakdown.total,
                    score_breakdown=breakdown,
                    scraped_at=datetime.now(UTC),
                    fetch_status=crawl.fetch_status,
                    subpages_crawled=0,
                )

            raw_ext, llm_err = await extract_supplier_structured(
                genai_client=self.genai_client,
                model=self.settings.gemini_extract_model,
                category=category,
                city=city,
                domain=candidate.domain,
                context_text=crawl.llm_context,
            )
            if not raw_ext:
                breakdown = score_supplier(
                    supplier_type="other",
                    target_city=city,
                    city_or_regions=[],
                    phones=crawl.dom_phones,
                    emails=crawl.dom_emails,
                    messengers=crawl.dom_messengers,
                    delivery_terms=None,
                    min_order=None,
                    price_info=None,
                    certificates_and_compliance=[],
                    dadata=None,
                    requirements=requirements,
                )
                return SupplierCard(
                    id=uuid.uuid4().hex[:12],
                    search_id=search_id,
                    source_type=candidate.source_type,
                    source_label=candidate.source_label,
                    source_url=crawl.final_url,
                    domain=candidate.domain,
                    company_name=candidate.title or candidate.domain,
                    supplier_type="other",
                    product_assortment_summary=llm_err or "Ошибка LLM-извлечения",
                    score=breakdown.total,
                    score_breakdown=breakdown,
                    scraped_at=datetime.now(UTC),
                    fetch_status="llm_error",
                    subpages_crawled=crawl.subpages_crawled,
                )

            if not raw_ext.is_relevant_supplier:
                return None

            cleaned = validate_and_clean_extraction(
                raw=raw_ext,
                full_source_text=crawl.full_raw_text,
                base_url=crawl.final_url,
                domain=candidate.domain,
                dom_phones=crawl.dom_phones,
                dom_emails=crawl.dom_emails,
                dom_messengers=crawl.dom_messengers,
            )
            s_type: SupplierType = cleaned.supplier_type  # type: ignore[assignment]
            breakdown = score_supplier(
                supplier_type=s_type,
                target_city=city,
                city_or_regions=cleaned.city_or_regions,
                phones=cleaned.phones,
                emails=cleaned.emails,
                messengers=cleaned.messengers,
                delivery_terms=cleaned.delivery_terms,
                min_order=cleaned.min_order,
                price_info=cleaned.price_info,
                certificates_and_compliance=cleaned.certificates_and_compliance,
                dadata=None,
                requirements=requirements,
                product_assortment_summary=cleaned.product_assortment_summary,
            )
            card = SupplierCard(
                id=uuid.uuid4().hex[:12],
                search_id=search_id,
                source_type=candidate.source_type,
                source_label=candidate.source_label,
                source_url=crawl.final_url,
                domain=candidate.domain,
                company_name=cleaned.company_name,
                legal_name=cleaned.legal_name,
                inn=cleaned.inn,
                supplier_type=s_type,
                city_or_regions=cleaned.city_or_regions,
                phones=cleaned.phones,
                emails=cleaned.emails,
                messengers=cleaned.messengers,
                min_order=cleaned.min_order,
                price_info=cleaned.price_info,
                delivery_terms=cleaned.delivery_terms,
                certificates_and_compliance=cleaned.certificates_and_compliance,
                product_assortment_summary=cleaned.product_assortment_summary,
                evidence_quotes=cleaned.evidence_quotes,
                dadata=None,
                score=breakdown.total,
                score_breakdown=breakdown,
                scraped_at=datetime.now(UTC),
                fetch_status="ok",
                subpages_crawled=crawl.subpages_crawled,
            )
            await self._emit(
                search_id,
                "supplier_ready",
                f"Разобрали карточку: {card.company_name}",
                {"domain": card.domain, "company_name": card.company_name},
            )
            return card

    async def run_search(
        self,
        search_id: str,
        category: str,
        city: str,
        requirements: list[str],
        sources: list[str],
    ) -> None:
        """Execute full sourcing pipeline for a search and persist final cards."""
        t0 = time.perf_counter()
        await self.db.update_search_status(search_id, "running")
        await self._emit(
            search_id,
            "discovery_started",
            f"Ищем поставщиков по запросу \"{category}\" ({city})...",
        )

        try:
            async with build_http_client() as http_client:
                async def _run_web() -> tuple[
                    list[SupplierCard],
                    list[SupplierCard],
                    list[str],
                    int,
                    int,
                    list[str],
                ]:
                    if "web" not in sources:
                        return [], [], [], 0, 0, []
                    connector = WebDiscoveryConnector(
                        genai_client=self.genai_client,
                        model=self.settings.gemini_discovery_model,
                        max_candidates=self.settings.max_crawl_sites,
                    )
                    discovery = await connector.discover(category, city, requirements)
                    await self._emit(
                        search_id,
                        "discovery_done",
                        f"Найдено сайтов-кандидатов: {len(discovery.candidates)} "
                        f"(источников в поиске: {discovery.raw_count})",
                        {
                            "candidates_count": len(discovery.candidates),
                            "raw_count": discovery.raw_count,
                            "errors": discovery.errors,
                        },
                    )
                    if not discovery.candidates:
                        return (
                            [],
                            [],
                            discovery.search_queries_used,
                            discovery.raw_count,
                            0,
                            discovery.errors,
                        )
                    sem = asyncio.Semaphore(5)
                    raw_cards = await asyncio.gather(
                        *[
                            self._process_candidate(
                                sem,
                                http_client,
                                search_id,
                                cand,
                                category,
                                city,
                                requirements,
                            )
                            for cand in discovery.candidates
                        ]
                    )
                    cards = [c for c in raw_cards if c is not None]
                    return (
                        [c for c in cards if c.fetch_status == "ok"],
                        [c for c in cards if c.fetch_status != "ok"],
                        discovery.search_queries_used,
                        discovery.raw_count,
                        len(discovery.candidates),
                        discovery.errors,
                    )

                async def _run_sensor() -> tuple[list[SupplierCard], int, list[str]]:
                    if (
                        "sensor" not in sources
                        or self.sensor_connector is None
                        or not self.sensor_connector.enabled
                    ):
                        return [], 0, []
                    await self._emit(
                        search_id,
                        "site_progress",
                        "Ищем свежие офферы в оптовых Telegram-чатах (Sensor)...",
                        {"source": "sensor"},
                    )
                    s_cards, scanned_cnt, s_errors = await self.sensor_connector.discover_suppliers(
                        search_id=search_id,
                        category=category,
                        city=city,
                        requirements=requirements,
                    )
                    await self._emit(
                        search_id,
                        "supplier_ready",
                        f"Telegram (Sensor): отобрано предложений - {len(s_cards)}",
                        {"source": "sensor", "count": len(s_cards)},
                    )
                    return s_cards, scanned_cnt, s_errors

                (
                    (web_ok, failed_cards, web_queries, raw_chunks, crawled_cnt, web_errors),
                    (sensor_cards, sensor_scanned, sensor_errors),
                ) = await asyncio.gather(_run_web(), _run_sensor())

                deduped_ok = deduplicate_cards([*web_ok, *sensor_cards])

                if self.dadata_enricher.enabled and deduped_ok:
                    await self._emit(
                        search_id,
                        "dadata_done",
                        "Проверяем юрлица в ЕГРЮЛ через DaData...",
                        {"stage": "started"},
                    )
                    dd_results = await asyncio.gather(
                        *[
                            self.dadata_enricher.enrich(
                                http_client, card.inn, card.legal_name, city=city
                            )
                            for card in deduped_ok
                        ]
                    )
                    for card, profile in zip(deduped_ok, dd_results, strict=True):
                        if profile:
                            card.dadata = profile
                            if not card.inn:
                                card.inn = profile.inn
                            if not card.legal_name and profile.short_name:
                                card.legal_name = profile.short_name
                            breakdown = score_supplier(
                                supplier_type=card.supplier_type,
                                target_city=city,
                                city_or_regions=card.city_or_regions,
                                phones=card.phones,
                                emails=card.emails,
                                messengers=card.messengers,
                                delivery_terms=card.delivery_terms,
                                min_order=card.min_order,
                                price_info=card.price_info,
                                certificates_and_compliance=card.certificates_and_compliance,
                                dadata=card.dadata,
                                requirements=requirements,
                                product_assortment_summary=card.product_assortment_summary,
                            )
                            card.score = breakdown.total
                            card.score_breakdown = breakdown

                final_ok = deduplicate_cards(deduped_ok)
                final_cards = final_ok + failed_cards
                final_cards.sort(key=lambda c: c.score, reverse=True)
                for card in final_cards:
                    await self.db.save_supplier(card)

            dadata_verified = sum(1 for c in final_ok if c.dadata is not None)
            sensor_saved = sum(1 for c in final_ok if c.source_type == "sensor")
            stats = {
                "duration_sec": round(time.perf_counter() - t0, 2),
                "raw_chunks": raw_chunks,
                "candidates_crawled": crawled_cnt,
                "relevant_saved": len(final_ok),
                "sensor_rows_scanned": sensor_scanned,
                "sensor_saved": sensor_saved,
                "failed_sites": len(failed_cards),
                "dadata_verified": dadata_verified,
                "search_queries_used": web_queries,
                "errors": [*web_errors, *sensor_errors],
            }
            await self.db.update_search_status(search_id, "completed", stats=stats)
            await self._emit(
                search_id,
                "complete",
                f"Готово! Поставщиков: {len(final_ok)} "
                f"(Telegram: {sensor_saved}, ЕГРЮЛ: {dadata_verified})",
                {"stats": stats},
            )
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            await self.db.update_search_status(search_id, "failed", error_message=err_msg)
            await self._emit(search_id, "error", f"Ошибка поиска: {err_msg}")
        finally:
            await self.bus.close(search_id)

    async def refresh_supplier(self, supplier_id: str) -> SupplierCard | None:
        """Re-crawl, re-validate, re-enrich with DaData, and re-score one supplier."""
        existing = await self.db.get_supplier(supplier_id)
        if not existing:
            return None
        if existing.source_type == "sensor":
            return existing
        search = await self.db.get_search(existing.search_id)
        city = search.city if search else ""
        category = search.category if search else ""
        requirements = search.requirements if search else []

        async with build_http_client() as http_client:
            crawl = await crawl_supplier_site(
                http_client=http_client,
                url=existing.source_url,
                domain=existing.domain,
                max_subpages=self.settings.max_subpages_per_site,
                crawl_subpages=True,
            )
            if crawl.fetch_status != "ok":
                existing.fetch_status = crawl.fetch_status
                existing.scraped_at = datetime.now(UTC)
                await self.db.update_supplier_card(existing)
                return await self.db.get_supplier(supplier_id)

            raw_ext, _ = await extract_supplier_structured(
                genai_client=self.genai_client,
                model=self.settings.gemini_extract_model,
                category=category,
                city=city,
                domain=existing.domain,
                context_text=crawl.llm_context,
            )
            if not raw_ext:
                return existing

            cleaned = validate_and_clean_extraction(
                raw=raw_ext,
                full_source_text=crawl.full_raw_text,
                base_url=crawl.final_url,
                domain=existing.domain,
                dom_phones=crawl.dom_phones,
                dom_emails=crawl.dom_emails,
                dom_messengers=crawl.dom_messengers,
            )
            profile = await self.dadata_enricher.enrich(
                http_client, cleaned.inn, cleaned.legal_name, city=city
            )
            inn_final = cleaned.inn or (profile.inn if profile else existing.inn)
            legal_final = cleaned.legal_name or (
                profile.short_name if profile else existing.legal_name
            )
            s_type: SupplierType = cleaned.supplier_type  # type: ignore[assignment]
            breakdown = score_supplier(
                supplier_type=s_type,
                target_city=city,
                city_or_regions=cleaned.city_or_regions,
                phones=cleaned.phones,
                emails=cleaned.emails,
                messengers=cleaned.messengers,
                delivery_terms=cleaned.delivery_terms,
                min_order=cleaned.min_order,
                price_info=cleaned.price_info,
                certificates_and_compliance=cleaned.certificates_and_compliance,
                dadata=profile,
                requirements=requirements,
                product_assortment_summary=cleaned.product_assortment_summary,
            )
            refreshed = SupplierCard(
                id=existing.id,
                search_id=existing.search_id,
                source_type=existing.source_type,
                source_label=existing.source_label,
                source_url=crawl.final_url,
                domain=existing.domain,
                company_name=cleaned.company_name,
                legal_name=legal_final,
                inn=inn_final,
                supplier_type=s_type,
                city_or_regions=cleaned.city_or_regions,
                phones=cleaned.phones,
                emails=cleaned.emails,
                messengers=cleaned.messengers,
                min_order=cleaned.min_order,
                price_info=cleaned.price_info,
                delivery_terms=cleaned.delivery_terms,
                certificates_and_compliance=cleaned.certificates_and_compliance,
                product_assortment_summary=cleaned.product_assortment_summary,
                evidence_quotes=cleaned.evidence_quotes,
                dadata=profile,
                score=breakdown.total,
                score_breakdown=breakdown,
                status=existing.status,
                notes=existing.notes,
                scraped_at=datetime.now(UTC),
                is_stale=False,
                fetch_status="ok",
                subpages_crawled=crawl.subpages_crawled,
            )
            await self.db.update_supplier_card(refreshed)
            return await self.db.get_supplier(supplier_id)
