"""Targeted discovery on Russian B2B supplier directories and manufacturer portals."""

from __future__ import annotations

import asyncio

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from backend.connectors.base import (
    ConnectorOutput,
    RawCandidate,
    SupplierConnector,
)
from backend.connectors.web_discovery import DEFAULT_HEADERS, resolve_redirect_url
from backend.pipeline.region_filter import is_ukrainian_domain, is_ukrainian_text


class B2BDirectoryConnector(SupplierConnector):
    """Discovers suppliers across readable Russian B2B marketplaces and factory portals."""

    source_type = "b2b"

    def __init__(
        self,
        genai_client: genai.Client,
        model: str = "gemini-3.5-flash-lite",
        max_candidates: int = 5,
    ) -> None:
        self.genai_client = genai_client
        self.model = model
        self.max_candidates = max_candidates

    async def discover(
        self,
        category: str,
        city: str,
        requirements: list[str],
    ) -> ConnectorOutput:
        """Query Google Search grounding with B2B marketplace and factory-direct bias."""
        req_clause = f" Требования: {', '.join(requirements)}." if requirements else ""
        prompt = (
            f"Найди 8 реальных оптовых поставщиков, баз и производителей на российских "
            f"B2B-порталах и справочниках (2gis.ru, yandex.ru/maps, pulscen.ru, optlist.ru, "
            f"supl.biz, agroserver.ru, foodmarkets.ru, meatinfo.ru, milknet.ru) "
            f'или сайтами заводов-производителей по товару "{category}" '
            f"с поставкой в г. {city} (РФ)."
            f"{req_clause}\n"
            "Исключи компании и сайты из Украины (.ua) и других стран. "
            "Приведи официальные страницы компаний, прайс-листы и прямые контакты."
        )

        try:
            resp = await self.genai_client.aio.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.1,
                ),
            )
        except genai_errors.APIError as exc:
            return ConnectorOutput(
                source_type="b2b",
                errors=[f"B2B discovery APIError {exc.code}: {exc.message}"],
            )
        except Exception as exc:
            return ConnectorOutput(
                source_type="b2b",
                errors=[f"B2B discovery failed: {type(exc).__name__}: {exc}"],
            )

        candidate = resp.candidates[0] if resp.candidates else None
        grounding_meta = getattr(candidate, "grounding_metadata", None)
        raw_chunks = getattr(grounding_meta, "grounding_chunks", None) or []
        web_queries = list(getattr(grounding_meta, "web_search_queries", None) or [])

        chunk_entries: list[tuple[str, str | None]] = []
        for ch in raw_chunks:
            web = getattr(ch, "web", None)
            uri = getattr(web, "uri", None) if web else None
            title = getattr(web, "title", None) if web else None
            if uri:
                chunk_entries.append((uri, title))

        if not chunk_entries:
            return ConnectorOutput(
                source_type="b2b",
                search_queries_used=web_queries,
                raw_count=0,
            )

        async with httpx.AsyncClient(headers=DEFAULT_HEADERS, timeout=12.0) as client:
            resolved = await asyncio.gather(
                *[resolve_redirect_url(client, uri, title) for uri, title in chunk_entries]
            )

        by_domain: dict[str, dict] = {}
        for item in resolved:
            if item["is_still_vertex"]:
                continue
            dom = item["domain"]
            if (
                not dom
                or item["domain_type"] == "social_or_media"
                or is_ukrainian_domain(dom)
                or is_ukrainian_text(item["title"])
            ):
                continue
            if dom not in by_domain:
                by_domain[dom] = item

        # Prioritize direct factories found in B2B search + readable B2B portals
        ordered = sorted(
            by_domain.values(),
            key=lambda d: 0 if d["domain_type"] == "b2b_catalog" else 1,
        )[: self.max_candidates]

        candidates = [
            RawCandidate(
                source_type="b2b",
                source_label="B2B-площадки и каталоги",
                url=item["resolved_url"],
                domain=item["domain"],
                domain_type=item["domain_type"],
                title=item["title"],
            )
            for item in ordered
        ]

        return ConnectorOutput(
            source_type="b2b",
            candidates=candidates,
            search_queries_used=web_queries,
            raw_count=len(chunk_entries),
        )
