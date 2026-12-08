"""End-to-end search orchestrator with in-memory SSE pub-sub progress streaming."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import httpx
from google import genai

from backend.config import Settings
from backend.connectors.b2b_directories import B2BDirectoryConnector
from backend.connectors.base import RawCandidate
from backend.connectors.maps_discovery import GoogleMapsConnector
from backend.connectors.sensor_telegram import SensorTelegramConnector
from backend.connectors.twogis import TwoGisConnector
from backend.connectors.web_discovery import WebDiscoveryConnector
from backend.enrichment.dadata import DaDataEnricher
from backend.pipeline.crawler import build_http_client, crawl_supplier_site
from backend.pipeline.extractor import extract_supplier_structured
from backend.pipeline.region_filter import (
    is_ukrainian_domain,
    is_ukrainian_supplier,
    text_matches_city,
)
from backend.pipeline.reviews import fetch_supplier_reputation
from backend.pipeline.scorer import score_supplier
from backend.pipeline.telegram_verify import extract_tme_handle, verify_telegram_handles
from backend.pipeline.validators import (
    deduplicate_cards,
    normalize_phones,
    validate_and_clean_extraction,
)
from backend.schemas import (
    EvidenceQuote,
    ProgressEvent,
    SupplierCard,
    SupplierType,
    VerifiedTelegramContact,
)
from backend.storage.db import Database

logger = logging.getLogger(__name__)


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
        """Signal subscribers the search is terminal and free its buffered history."""
        for q in list(self._subscribers.get(search_id, [])):
            await q.put(None)
        self._subscribers.pop(search_id, None)
        self._history.pop(search_id, None)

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
        twogis_connector: TwoGisConnector | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.bus = progress_bus
        self.genai_client = genai_client
        self.dadata_enricher = dadata_enricher
        self.sensor_connector = sensor_connector
        self.twogis_connector = twogis_connector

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

    def _build_card_from_maps_extra(
        self,
        search_id: str,
        candidate: RawCandidate,
        city: str,
        requirements: list[str],
        site_note: str | None = None,
    ) -> SupplierCard | None:
        extra = candidate.extra or {}
        phone = extra.get("phone")
        phones = normalize_phones([phone]) if phone else []
        address = extra.get("address")
        rating = extra.get("rating")
        reviews_count = extra.get("reviews_count")
        maps_url = extra.get("maps_url") or candidate.url
        desc = extra.get("description") or ""
        company_name = extra.get("maps_title") or candidate.title or candidate.domain

        if is_ukrainian_supplier(
            domain=candidate.domain,
            source_url=maps_url,
            company_name=company_name,
            address=address,
            phones=phones,
            product_assortment_summary=desc,
        ):
            return None

        if not address or text_matches_city(address, city):
            city_regions = [city]
            delivery_text = f"Адрес в {city}: {address}" if address else None
            stored_delivery = f"Склад / точка: {address}" if address else None
        else:
            city_regions = [address]
            delivery_text = f"Адрес: {address}"
            stored_delivery = f"Склад / точка: {address}"

        summary_parts = [p for p in (desc, site_note) if p]
        summary = (
            ". ".join(summary_parts)
            if summary_parts
            else f"Оптовая компания в г. {city} (Карты и справочники)"
        )

        evidence: list[EvidenceQuote] = []
        if address:
            evidence.append(
                EvidenceQuote(
                    field="delivery_terms",
                    quote=address,
                    source_url=maps_url,
                    verified=True,
                )
            )

        breakdown = score_supplier(
            supplier_type="wholesaler",
            target_city=city,
            city_or_regions=city_regions,
            phones=phones,
            emails=[],
            messengers=[],
            delivery_terms=delivery_text,
            min_order=None,
            price_info=None,
            certificates_and_compliance=[],
            dadata=None,
            requirements=requirements,
            product_assortment_summary=summary,
            rating=rating,
            reviews_count=reviews_count,
            address=address,
        )
        return SupplierCard(
            id=uuid.uuid4().hex[:12],
            search_id=search_id,
            source_type=candidate.source_type,
            source_label=candidate.source_label,
            source_url=maps_url,
            domain="maps.google.com",
            company_name=company_name,
            supplier_type="wholesaler",
            city_or_regions=city_regions,
            phones=phones,
            delivery_terms=stored_delivery,
            product_assortment_summary=summary,
            evidence_quotes=evidence,
            dadata=None,
            score=breakdown.total,
            score_breakdown=breakdown,
            scraped_at=datetime.now(UTC),
            fetch_status="ok",
            subpages_crawled=0,
            rating=rating,
            reviews_count=reviews_count,
            address=address,
            maps_url=maps_url,
        )

    @staticmethod
    def _merge_candidates_before_crawl(
        *groups: list[RawCandidate],
    ) -> list[RawCandidate]:
        """Deduplicate discovered website candidates by domain while preserving Maps metadata."""
        merged: list[RawCandidate] = []
        by_domain: dict[str, RawCandidate] = {}

        for grp in groups:
            for cand in grp:
                extra = cand.extra or {}
                if cand.source_type == "maps" and not extra.get("has_usable_site", True):
                    merged.append(cand)
                    continue
                existing = by_domain.get(cand.domain)
                if not existing:
                    by_domain[cand.domain] = cand
                    merged.append(cand)
                else:
                    # Merge Maps metadata into Web/B2B candidate or vice versa
                    if extra and not existing.extra:
                        existing.extra = dict(extra)
                    elif extra and existing.extra:
                        for k, v in extra.items():
                            if v is not None and k not in existing.extra:
                                existing.extra[k] = v
                    if cand.source_type == "maps" and existing.source_type != "maps":
                        existing.source_label = f"{existing.source_label} + Карты"

        return merged

    @asynccontextmanager
    async def _tme_http_client(
        self, default_client: httpx.AsyncClient
    ) -> AsyncIterator[httpx.AsyncClient]:
        """Use configured outbound proxy for t.me when direct egress is blocked."""
        proxy = self.settings.gemini_proxy_url.strip() or None
        if not proxy:
            yield default_client
            return
        async with httpx.AsyncClient(
            headers=default_client.headers,
            timeout=8.0,
            proxy=proxy,
        ) as proxied:
            yield proxied

    @staticmethod
    def _rescore_card(card: SupplierCard, city: str, requirements: list[str]) -> None:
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
            rating=card.rating,
            reviews_count=card.reviews_count,
            telegram_contacts=card.telegram_contacts,
            reputation=card.reputation,
            address=card.address,
        )
        card.score = breakdown.total
        card.score_breakdown = breakdown

    async def _verify_and_rescore_cards(
        self,
        http_client: httpx.AsyncClient,
        cards: list[SupplierCard],
        city: str,
        requirements: list[str],
    ) -> None:
        """Verify Telegram handle entity types and recompute contact scores."""
        tg_cache: dict[str, VerifiedTelegramContact | None] = {}

        async def _verify_one(card: SupplierCard, tme_client: httpx.AsyncClient) -> None:
            if not card.messengers:
                return
            known_persons: set[str] = set()
            if card.source_type == "sensor" and card.messengers:
                first_h = extract_tme_handle(card.messengers[0])
                if first_h:
                    known_persons.add(first_h.lower())
            cleaned_urls, tg_contacts = await verify_telegram_handles(
                tme_client,
                card.messengers,
                known_person_handles=known_persons,
                cache=tg_cache,
            )
            card.messengers = cleaned_urls
            card.telegram_contacts = tg_contacts
            self._rescore_card(card, city, requirements)

        async with self._tme_http_client(http_client) as tme_client:
            await asyncio.gather(*[_verify_one(c, tme_client) for c in cards if c.messengers])

    async def _enrich_reputation_for_cards(
        self,
        http_client: httpx.AsyncClient,
        cards: list[SupplierCard],
        city: str,
        requirements: list[str],
    ) -> None:
        """Fetch grounded public reviews for Top-N suppliers without failing the search."""
        if not cards:
            return

        async def _one(card: SupplierCard) -> None:
            try:
                card.reputation = await fetch_supplier_reputation(
                    self.genai_client,
                    http_client,
                    model=self.settings.gemini_extract_model,
                    supplier=card,
                    city=city,
                )
                self._rescore_card(card, city, requirements)
            except Exception:
                logger.warning(
                    "Reputation enrichment failed for %s (%s)",
                    card.company_name,
                    card.domain,
                    exc_info=True,
                )

        await asyncio.gather(*[_one(c) for c in cards])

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
        if is_ukrainian_domain(candidate.domain) or is_ukrainian_domain(candidate.url):
            return None
        extra = candidate.extra or {}
        if candidate.source_type == "maps" and not extra.get("has_usable_site", True):
            card = self._build_card_from_maps_extra(
                search_id=search_id,
                candidate=candidate,
                city=city,
                requirements=requirements,
            )
            if card is None:
                return None
            await self._emit(
                search_id,
                "supplier_ready",
                f"Карты: {card.company_name}",
                {"domain": card.domain, "company_name": card.company_name},
            )
            return card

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
            if is_ukrainian_domain(crawl.final_url):
                return None

            if crawl.fetch_status != "ok":
                if extra.get("maps_url"):
                    return self._build_card_from_maps_extra(
                        search_id=search_id,
                        candidate=candidate,
                        city=city,
                        requirements=requirements,
                        site_note=(
                            f"Сайт {candidate.domain} недоступен при обходе; "
                            "данные из Карт и справочников"
                        ),
                    )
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
                if extra.get("maps_url"):
                    return self._build_card_from_maps_extra(
                        search_id=search_id,
                        candidate=candidate,
                        city=city,
                        requirements=requirements,
                    )
                if is_ukrainian_supplier(
                    domain=candidate.domain,
                    source_url=crawl.final_url,
                    company_name=candidate.title,
                    phones=crawl.dom_phones,
                    emails=crawl.dom_emails,
                    messengers=crawl.dom_messengers,
                ):
                    return None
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

            maps_phone = extra.get("phone")
            dom_phones = [*crawl.dom_phones, maps_phone] if maps_phone else crawl.dom_phones
            full_text = f"{crawl.full_raw_text}\n{extra.get('raw_text', '')}"

            cleaned = validate_and_clean_extraction(
                raw=raw_ext,
                full_source_text=full_text,
                base_url=crawl.final_url,
                domain=candidate.domain,
                dom_phones=dom_phones,
                dom_emails=crawl.dom_emails,
                dom_messengers=crawl.dom_messengers,
            )
            rating = extra.get("rating")
            reviews_count = extra.get("reviews_count")
            address = extra.get("address")
            maps_url = extra.get("maps_url")

            if is_ukrainian_supplier(
                domain=candidate.domain,
                source_url=crawl.final_url,
                company_name=cleaned.company_name,
                legal_name=cleaned.legal_name,
                city_or_regions=cleaned.city_or_regions,
                address=address,
                delivery_terms=cleaned.delivery_terms,
                price_info=cleaned.price_info,
                phones=cleaned.phones,
                emails=cleaned.emails,
                messengers=cleaned.messengers,
                product_assortment_summary=cleaned.product_assortment_summary,
                extra_texts=[eq.quote for eq in cleaned.evidence_quotes],
            ):
                return None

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
                rating=rating,
                reviews_count=reviews_count,
                address=address,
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
                rating=rating,
                reviews_count=reviews_count,
                address=address,
                maps_url=maps_url,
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
                async def _discover_web() -> tuple[list[RawCandidate], list[str], int, list[str]]:
                    if "web" not in sources:
                        return [], [], 0, []
                    connector = WebDiscoveryConnector(
                        genai_client=self.genai_client,
                        model=self.settings.gemini_discovery_model,
                        max_candidates=self.settings.max_crawl_sites,
                    )
                    out = await connector.discover(category, city, requirements)
                    return out.candidates, out.search_queries_used, out.raw_count, out.errors

                async def _discover_maps() -> tuple[list[RawCandidate], int, list[str]]:
                    if "maps" not in sources:
                        return [], 0, []
                    connector = GoogleMapsConnector(
                        genai_client=self.genai_client,
                        model=self.settings.gemini_discovery_model,
                        max_candidates=self.settings.max_maps_places,
                    )
                    out = await connector.discover(category, city, requirements)
                    return out.candidates, out.raw_count, out.errors

                async def _discover_b2b() -> tuple[list[RawCandidate], list[str], int, list[str]]:
                    if "b2b" not in sources:
                        return [], [], 0, []
                    connector = B2BDirectoryConnector(
                        genai_client=self.genai_client,
                        model=self.settings.gemini_discovery_model,
                        max_candidates=self.settings.max_b2b_sites,
                    )
                    out = await connector.discover(category, city, requirements)
                    return out.candidates, out.search_queries_used, out.raw_count, out.errors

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

                async def _run_twogis() -> tuple[list[SupplierCard], int, list[str]]:
                    if (
                        "twogis" not in sources
                        or self.twogis_connector is None
                        or not self.twogis_connector.enabled
                    ):
                        return [], 0, []
                    await self._emit(
                        search_id,
                        "site_progress",
                        "Запрашиваем локальные организации через 2GIS API...",
                        {"source": "twogis"},
                    )
                    g_cards, g_cnt, g_errors = await self.twogis_connector.discover_suppliers(
                        http_client=http_client,
                        search_id=search_id,
                        category=category,
                        city=city,
                        requirements=requirements,
                    )
                    await self._emit(
                        search_id,
                        "supplier_ready",
                        f"2GIS API: найдено компаний - {len(g_cards)}",
                        {"source": "twogis", "count": len(g_cards)},
                    )
                    return g_cards, g_cnt, g_errors

                (
                    (web_cands, web_queries, web_raw, web_errors),
                    (maps_cands, maps_raw, maps_errors),
                    (b2b_cands, b2b_queries, b2b_raw, b2b_errors),
                    (sensor_cards, sensor_scanned, sensor_errors),
                    (twogis_cards, twogis_scanned, twogis_errors),
                ) = await asyncio.gather(
                    _discover_web(),
                    _discover_maps(),
                    _discover_b2b(),
                    _run_sensor(),
                    _run_twogis(),
                )

                all_crawl_cands = self._merge_candidates_before_crawl(
                    web_cands, maps_cands, b2b_cands
                )
                raw_chunks = web_raw + maps_raw + b2b_raw
                all_discovery_errors = [
                    *web_errors,
                    *maps_errors,
                    *b2b_errors,
                    *sensor_errors,
                    *twogis_errors,
                ]

                await self._emit(
                    search_id,
                    "discovery_done",
                    f"Найдено кандидатов: {len(all_crawl_cands)} "
                    f"(Web: {len(web_cands)}, Карты: {len(maps_cands)}, B2B: {len(b2b_cands)})",
                    {
                        "candidates_count": len(all_crawl_cands),
                        "raw_count": raw_chunks,
                        "errors": all_discovery_errors,
                    },
                )

                if all_crawl_cands:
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
                            for cand in all_crawl_cands
                        ]
                    )
                    cards = [c for c in raw_cards if c is not None]
                    crawl_ok = [c for c in cards if c.fetch_status == "ok"]
                    failed_cards = [c for c in cards if c.fetch_status != "ok"]
                else:
                    crawl_ok = []
                    failed_cards = []

                crawled_cnt = len(all_crawl_cands)
                all_queries = [*web_queries, *b2b_queries]
                deduped_ok = deduplicate_cards([*crawl_ok, *sensor_cards, *twogis_cards])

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
                                http_client,
                                card.inn,
                                card.legal_name or card.company_name,
                                city=city,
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
                                rating=card.rating,
                                reviews_count=card.reviews_count,
                                address=card.address,
                            )
                            card.score = breakdown.total
                            card.score_breakdown = breakdown

                final_ok = deduplicate_cards(deduped_ok)
                await self._verify_and_rescore_cards(http_client, final_ok, city, requirements)
                final_ok.sort(key=lambda c: c.score, reverse=True)
                if final_ok:
                    top_for_reviews = final_ok[:3]
                    await self._emit(
                        search_id,
                        "site_progress",
                        "Проверяем отзывы в сети для Топ-3 поставщиков...",
                        {"stage": "reviews", "count": len(top_for_reviews)},
                    )
                    await self._enrich_reputation_for_cards(
                        http_client, top_for_reviews, city, requirements
                    )
                final_cards = final_ok + failed_cards
                final_cards.sort(key=lambda c: c.score, reverse=True)
                for card in final_cards:
                    await self.db.save_supplier(card)

            dadata_verified = sum(1 for c in final_ok if c.dadata is not None)
            sensor_saved = sum(1 for c in final_ok if c.source_type == "sensor")
            maps_saved = sum(1 for c in final_ok if c.source_type == "maps")
            b2b_saved = sum(1 for c in final_ok if c.source_type == "b2b")
            twogis_saved = sum(1 for c in final_ok if c.source_type == "twogis")
            stats = {
                "duration_sec": round(time.perf_counter() - t0, 2),
                "raw_chunks": raw_chunks,
                "candidates_crawled": crawled_cnt,
                "relevant_saved": len(final_ok),
                "maps_saved": maps_saved,
                "b2b_saved": b2b_saved,
                "twogis_scanned": twogis_scanned,
                "twogis_saved": twogis_saved,
                "sensor_rows_scanned": sensor_scanned,
                "sensor_saved": sensor_saved,
                "failed_sites": len(failed_cards),
                "dadata_verified": dadata_verified,
                "search_queries_used": all_queries,
                "errors": all_discovery_errors,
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
            logger.exception("Search %s failed: %s", search_id, err_msg)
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
            async with self._tme_http_client(http_client) as tme_client:
                cleaned_urls, tg_contacts = await verify_telegram_handles(
                    tme_client, cleaned.messengers
                )
            breakdown = score_supplier(
                supplier_type=s_type,
                target_city=city,
                city_or_regions=cleaned.city_or_regions,
                phones=cleaned.phones,
                emails=cleaned.emails,
                messengers=cleaned_urls,
                delivery_terms=cleaned.delivery_terms,
                min_order=cleaned.min_order,
                price_info=cleaned.price_info,
                certificates_and_compliance=cleaned.certificates_and_compliance,
                dadata=profile,
                requirements=requirements,
                product_assortment_summary=cleaned.product_assortment_summary,
                rating=existing.rating,
                reviews_count=existing.reviews_count,
                telegram_contacts=tg_contacts,
                reputation=existing.reputation,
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
                messengers=cleaned_urls,
                telegram_contacts=tg_contacts,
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
                rating=existing.rating,
                reviews_count=existing.reviews_count,
                address=existing.address,
                maps_url=existing.maps_url,
                reputation=existing.reputation,
            )
            await self.db.update_supplier_card(refreshed)
            return await self.db.get_supplier(supplier_id)

    async def check_supplier_reviews(self, supplier_id: str) -> SupplierCard | None:
        """Fetch grounded web reviews for one supplier, rescore, and persist."""
        existing = await self.db.get_supplier(supplier_id)
        if not existing:
            return None
        search = await self.db.get_search(existing.search_id)
        fallback_city = existing.city_or_regions[0] if existing.city_or_regions else ""
        city = search.city if search else fallback_city
        requirements = search.requirements if search else []

        async with build_http_client(timeout=10.0) as http_client:
            reputation = await fetch_supplier_reputation(
                self.genai_client,
                http_client,
                model=self.settings.gemini_extract_model,
                supplier=existing,
                city=city,
            )
        existing.reputation = reputation
        self._rescore_card(existing, city, requirements)
        await self.db.update_supplier_card(existing)
        return await self.db.get_supplier(supplier_id)
