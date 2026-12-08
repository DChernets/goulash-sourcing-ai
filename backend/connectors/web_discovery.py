"""Web supplier discovery connector via Gemini Google Search Grounding."""

from __future__ import annotations

import asyncio
import ssl
from urllib.parse import urljoin, urlparse

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from backend.connectors.base import (
    ConnectorOutput,
    DomainType,
    RawCandidate,
    SupplierConnector,
)
from backend.pipeline.region_filter import is_ukrainian_domain, is_ukrainian_text

B2B_CATALOG_DOMAINS = {
    "supl.biz",
    "prod.center",
    "tiu.ru",
    "blizko.ru",
    "all.biz",
    "agroserver.ru",
    "foodmarkets.ru",
    "meatinfo.ru",
    "milknet.ru",
    "alligator.market",
}

SOCIAL_OR_MEDIA_DOMAINS = {
    "vk.com",
    "vk.ru",
    "ok.ru",
    "instagram.com",
    "facebook.com",
    "youtube.com",
    "youtu.be",
    "dzen.ru",
    "t.me",
    "telegram.me",
    "wikipedia.org",
    "rbc.ru",
    "habr.com",
    "e1.ru",
    "ria.ru",
    "tass.ru",
    "lenta.ru",
    "kommersant.ru",
    "kp.ru",
    "fontanka.ru",
    "avito.ru",
    "ozon.ru",
    "wildberries.ru",
    "market.yandex.ru",
    "megamarket.ru",
    "sbermarket.ru",
    "kuper.ru",
    "yandex.ru",
    "ya.ru",
    "2gis.ru",
    "zoon.ru",
    "yell.ru",
    "flamp.ru",
    "irecommend.ru",
    "otzovik.com",
    "hh.ru",
    "superjob.ru",
    "rusprofile.ru",
    "list-org.com",
    "checko.ru",
    "sbis.ru",
    "spark-interfax.ru",
    "optlist.ru",
    "pulscen.ru",
    "google.com",
    "google.ru",
    "maps.google.com",
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.5",
}


def normalize_domain(url: str) -> str:
    """Return lowercase hostname stripped of leading www."""
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def matches_domain_set(domain: str, domain_set: set[str]) -> bool:
    """Return True if domain matches any reference domain or its subdomain."""
    return any(domain == ref or domain.endswith(f".{ref}") for ref in domain_set)


def classify_domain(domain: str) -> DomainType:
    """Classify domain into direct supplier site, B2B catalog, or social/media."""
    if not domain or matches_domain_set(domain, SOCIAL_OR_MEDIA_DOMAINS):
        return "social_or_media"
    if matches_domain_set(domain, B2B_CATALOG_DOMAINS):
        return "b2b_catalog"
    return "direct_site"


def classify_http_exception(exc: Exception) -> tuple[str, str]:
    """Map an httpx/network exception into an explicit error category and message."""
    if isinstance(exc, httpx.TimeoutException):
        return "timeout", f"{type(exc).__name__}: {exc}"
    cur: BaseException | None = exc
    while cur is not None:
        if isinstance(cur, ssl.SSLError):
            return "ssl_error", f"{type(cur).__name__}: {cur}"
        cur = cur.__cause__ or cur.__context__
    msg = str(exc)
    if "SSL" in msg.upper() or "CERTIFICATE_VERIFY_FAILED" in msg.upper():
        return "ssl_error", f"{type(exc).__name__}: {msg}"
    return "other_error", f"{type(exc).__name__}: {msg}"


async def resolve_redirect_url(
    client: httpx.AsyncClient, raw_url: str, title: str | None
) -> dict:
    """Follow grounding redirect hops explicitly without downloading full bodies."""
    current = raw_url
    error_code: str | None = None
    error_detail: str | None = None

    for _ in range(8):
        try:
            async with client.stream("GET", current, follow_redirects=False) as resp:
                location = resp.headers.get("location")
                if resp.status_code in (301, 302, 303, 307, 308) and location:
                    current = urljoin(str(resp.url), location)
                    continue
                current = str(resp.url)
                break
        except Exception as exc:
            error_code, error_detail = classify_http_exception(exc)
            break

    domain = normalize_domain(current)
    is_still_vertex = "vertexaisearch.cloud.google.com" in domain
    return {
        "raw_uri": raw_url,
        "title": title,
        "resolved_url": current,
        "domain": domain,
        "domain_type": classify_domain(domain),
        "error_code": error_code,
        "error_detail": error_detail,
        "is_still_vertex": is_still_vertex,
    }


class WebDiscoveryConnector(SupplierConnector):
    """Discovers direct Russian B2B food/HoReCa suppliers via Gemini Search Grounding."""

    source_type = "web"

    def __init__(
        self,
        genai_client: genai.Client,
        model: str = "gemini-3.5-flash-lite",
        max_candidates: int = 8,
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
        """Query Google Search grounding, resolve redirects, and select top unique domains."""
        req_clause = ""
        if requirements:
            req_clause = f"\nУчитывай дополнительные требования: {', '.join(requirements)}."

        prompt = (
            "Найди 10-12 реальных российских B2B/HoReCa поставщиков, производителей или оптовых "
            f"дистрибьюторов по запросу: '{category}' в городе '{city}' "
            "(или с регулярной оптовой доставкой туда по РФ).\n"
            "Исключи розничные супермаркеты для физлиц, новостные статьи, блоги, "
            "а также компании и сайты из Украины (.ua) и других стран."
            f"{req_clause}\n"
            "Для каждого найденного поставщика укажи название компании, официальный сайт "
            "и известные условия работы."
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
                source_type="web",
                errors=[f"Gemini Search Grounding APIError {exc.code}: {exc.message}"],
            )
        except Exception as exc:
            return ConnectorOutput(
                source_type="web",
                errors=[f"Gemini Search Grounding failed: {type(exc).__name__}: {exc}"],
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
                source_type="web",
                search_queries_used=web_queries,
                raw_count=0,
                errors=["Поиск не вернул источников (grounding_chunks пустой)."],
            )

        async with httpx.AsyncClient(headers=DEFAULT_HEADERS, timeout=12.0) as client:
            resolved = await asyncio.gather(
                *[resolve_redirect_url(client, uri, title) for uri, title in chunk_entries]
            )

        errors: list[str] = []
        by_domain: dict[str, dict] = {}
        for item in resolved:
            if item["is_still_vertex"]:
                if item["error_code"]:
                    errors.append(f"Redirect timeout/error: {item['error_code']}")
                continue
            dom = item["domain"]
            if not dom or is_ukrainian_domain(dom) or is_ukrainian_text(item["title"]):
                continue
            if dom not in by_domain:
                by_domain[dom] = item

        unique_items = list(by_domain.values())
        direct_sites = [d for d in unique_items if d["domain_type"] == "direct_site"]
        catalogs = [d for d in unique_items if d["domain_type"] == "b2b_catalog"]

        selected = direct_sites[: max(0, self.max_candidates - 1)]
        remaining_slots = self.max_candidates - len(selected)
        if remaining_slots > 0 and catalogs:
            selected.append(catalogs[0])
            remaining_slots -= 1
        if remaining_slots > 0:
            already = {s["domain"] for s in selected}
            for d in direct_sites:
                if d["domain"] not in already and remaining_slots > 0:
                    selected.append(d)
                    already.add(d["domain"])
                    remaining_slots -= 1

        candidates = [
            RawCandidate(
                source_type="web",
                source_label="Web · Поиск по сайту",
                url=item["resolved_url"],
                domain=item["domain"],
                domain_type=item["domain_type"],
                title=item["title"],
            )
            for item in selected
        ]

        return ConnectorOutput(
            source_type="web",
            candidates=candidates,
            search_queries_used=web_queries,
            raw_count=len(chunk_entries),
            errors=errors,
        )
