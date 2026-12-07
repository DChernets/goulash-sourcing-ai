"""Grounded web reviews and reputation collector via Russian review platforms."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from backend.connectors.web_discovery import DEFAULT_HEADERS, resolve_redirect_url
from backend.pipeline.decision import call_genai_with_retry
from backend.schemas import (
    ReviewSentiment,
    ReviewSnippet,
    ReviewSource,
    SupplierCard,
    SupplierReputation,
)


class _SnippetRaw(BaseModel):
    platform: str = ""
    author: str | None = None
    date: str | None = None
    rating: float | None = None
    quote: str = ""


class _ReputationRaw(BaseModel):
    sentiment: ReviewSentiment = "not_found"
    rating_estimate: float | None = None
    summary: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    snippets: list[_SnippetRaw] = Field(default_factory=list)


def unwrap_review_url(url: str) -> str:
    """Decode wrapper redirects like 2gis.ru/museum?return_url=... into direct review URLs."""
    cleaned = (url or "").strip()
    if not cleaned:
        return cleaned
    try:
        parsed = urlparse(cleaned)
        host = (parsed.netloc or "").lower()
        if "2gis.ru" in host and parsed.path.startswith("/museum"):
            qs = parse_qs(parsed.query)
            target = (qs.get("return_url") or [""])[0].strip()
            if target.startswith(("http://", "https://")):
                return unquote(target)
    except Exception:
        pass
    return cleaned


def human_review_source_title(url: str, fallback: str = "") -> str:
    """Return human-readable platform title for known Russian review domains."""
    low = (url or "").lower()
    if "2gis.ru" in low:
        return "Отзывы в 2ГИС"
    if "yandex.ru/maps" in low or "yandex.ru" in low:
        return "Отзывы на Яндекс Картах"
    if "otzovik.com" in low:
        return "Отзовик"
    if "flamp.ru" in low:
        return "Фламп"
    if "zoon.ru" in low:
        return "Zoon"
    if "irecommend.ru" in low:
        return "IRecommend"
    if "yell.ru" in low:
        return "Yell"
    if "dreamjob.ru" in low:
        return "DreamJob (о работодателе)"
    if any(d in low for d in ("tbank.ru", "rusprofile.ru", "checko.ru", "sbis.ru")):
        return "Профиль контрагента"
    return fallback.strip() or (urlparse(url).netloc or url)


def _match_source_url_for_platform(platform: str, sources: list[ReviewSource]) -> str | None:
    if not sources:
        return None
    p = (platform or "").lower()
    if "2гис" in p or "2gis" in p:
        for s in sources:
            if "2gis.ru" in s.url.lower():
                return s.url
    if "яндекс" in p or "yandex" in p:
        for s in sources:
            if "yandex" in s.url.lower():
                return s.url
    if "отзовик" in p or "otzovik" in p:
        for s in sources:
            if "otzovik" in s.url.lower():
                return s.url
    if "фламп" in p or "flamp" in p:
        for s in sources:
            if "flamp" in s.url.lower():
                return s.url
    if "zoon" in p:
        for s in sources:
            if "zoon" in s.url.lower():
                return s.url
    return sources[0].url


def _extract_json_block(text: str) -> dict | None:
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    candidate = fenced.group(1) if fenced else None
    if not candidate:
        raw_match = re.search(r"\{.*\}", text, re.DOTALL)
        candidate = raw_match.group(0) if raw_match else None
    if not candidate:
        return None
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


async def fetch_supplier_reputation(
    genai_client: genai.Client,
    http_client: httpx.AsyncClient,
    *,
    model: str,
    supplier: SupplierCard,
    city: str,
) -> SupplierReputation:
    """Search public RU review sites via grounded Gemini Search and return concrete excerpts."""
    now = datetime.now(UTC)
    target_names = [supplier.company_name]
    if supplier.legal_name and supplier.legal_name.lower() != supplier.company_name.lower():
        target_names.append(supplier.legal_name)
    inn_part = f", ИНН {supplier.inn}" if supplier.inn else ""
    domain_part = (
        f", сайт {supplier.domain}"
        if supplier.domain and not supplier.domain.startswith("t.me")
        else ""
    )
    city_part = f" ({city})" if city else ""

    prompt = (
        f"Найди реальные отзывы клиентов, партнёров и рейтинг в интернете о поставщике "
        f"\"{', '.join(target_names)}\"{inn_part}{domain_part}{city_part} на российских площадках "
        f"(Яндекс Карты, 2ГИС, Фламп, Отзовик, Zoon, Yell, Rusprofile / арбитраж).\n\n"
        "СТРОГИЕ ПРАВИЛА:\n"
        "1. Обязательно выполни веб-поиск и опирайся ТОЛЬКО на найденные страницы.\n"
        "2. ЗАПРЕЩЕНЫ общие шаблонные фразы вроде 'хороший ассортимент и вежливый персонал', "
        "если этого нет в конкретных отзывах.\n"
        "3. В поле snippets приведи 1-3 конкретных фрагмента реальных отзывов из выдачи "
        "(товар, сроки доставки, качество, претензии). Если текстов отзывов "
        "в выдаче нет - оставляй snippets: [], не выдумывай цитаты.\n"
        "4. Если отзывов о репутации не найдено - ставь sentiment=\"not_found\", "
        "summary=\"Подтверждённых отзывов в открытых источниках не найдено\".\n"
        "5. Используй только дефис \"-\" и прямые кавычки \"...\".\n\n"
        "Сначала в 2-3 предложениях перечисли реально найденные факты и оценки, "
        "а в самом конце приложи блок ```json с полями:\n"
        "{\n"
        '  "sentiment": "positive" | "mixed" | "negative" | "not_found",\n'
        '  "rating_estimate": число от 1.0 до 5.0 или null,\n'
        '  "summary": "конкретный вывод по реальным фактам из отзывов (1-2 предложения)",\n'
        '  "pros": ["конкретный плюс из отзывов (до 3)"],\n'
        '  "cons": ["конкретный минус/жалоба из отзывов (до 3)"],\n'
        '  "snippets": [\n'
        "    {\n"
        '      "platform": "2ГИС | Яндекс Карты | Отзовик | Фламп",\n'
        '      "author": "имя/профиль автора или null",\n'
        '      "date": "дата/год отзыва или null",\n'
        '      "rating": оценка 1-5 или null,\n'
        '      "quote": "конкретный пересказ или цитата отзыва"\n'
        "    }\n"
        "  ]\n"
        "}"
    )

    resp = await call_genai_with_retry(
        genai_client,
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.1,
        ),
    )

    candidate = resp.candidates[0] if getattr(resp, "candidates", None) else None
    grounding_meta = getattr(candidate, "grounding_metadata", None)
    raw_chunks = getattr(grounding_meta, "grounding_chunks", None) or []

    chunk_entries: list[tuple[str, str | None]] = []
    for ch in raw_chunks:
        web = getattr(ch, "web", None)
        uri = getattr(web, "uri", None) if web else None
        title = getattr(web, "title", None) if web else None
        if uri:
            chunk_entries.append((uri, title))

    sources: list[ReviewSource] = []
    seen_urls: set[str] = set()
    own_dom = (supplier.domain or "").lower().removeprefix("www.")

    if chunk_entries:
        resolved = await asyncio.gather(
            *[
                resolve_redirect_url(http_client, uri, title)
                for uri, title in chunk_entries[:8]
            ]
        )
        for item in resolved:
            if item.get("is_still_vertex"):
                continue
            final_url = unwrap_review_url(item.get("resolved_url") or "")
            dom = (item.get("domain") or "").lower().removeprefix("www.")
            if not final_url or not dom:
                continue
            if own_dom and dom == own_dom:
                continue
            if final_url not in seen_urls:
                seen_urls.add(final_url)
                sources.append(
                    ReviewSource(
                        title=human_review_source_title(final_url, item.get("title") or dom),
                        url=final_url,
                    )
                )

    parsed_dict = _extract_json_block(getattr(resp, "text", "") or "")
    if parsed_dict and isinstance(parsed_dict.get("sentiment"), str):
        raw_sent = parsed_dict["sentiment"].strip().lower()
        if raw_sent not in ("positive", "mixed", "negative", "not_found"):
            if "полож" in raw_sent or "хорош" in raw_sent:
                parsed_dict["sentiment"] = "positive"
            elif "смеш" in raw_sent or "нейтр" in raw_sent:
                parsed_dict["sentiment"] = "mixed"
            elif "негат" in raw_sent or "отриц" in raw_sent or "плох" in raw_sent:
                parsed_dict["sentiment"] = "negative"
            else:
                parsed_dict["sentiment"] = "not_found"
    parsed = _ReputationRaw.model_validate(parsed_dict) if parsed_dict else _ReputationRaw()

    if not sources or parsed.sentiment == "not_found":
        return SupplierReputation(
            sentiment="not_found",
            rating_estimate=None,
            summary="Подтверждённых отзывов в открытых источниках не найдено",
            pros=[],
            cons=[],
            snippets=[],
            sources=sources[:5],
            checked_at=now,
        )

    rating_val = parsed.rating_estimate
    if rating_val is not None and not (1.0 <= rating_val <= 5.0):
        rating_val = None

    snippets: list[ReviewSnippet] = []
    for raw_sn in parsed.snippets[:3]:
        q_text = (raw_sn.quote or "").strip()
        if len(q_text) < 8:
            continue
        sn_rating = (
            round(raw_sn.rating, 1)
            if raw_sn.rating is not None and 1.0 <= raw_sn.rating <= 5.0
            else None
        )
        snippets.append(
            ReviewSnippet(
                platform=(raw_sn.platform or "").strip() or "Отзыв в сети",
                author=raw_sn.author.strip() if raw_sn.author else None,
                date=raw_sn.date.strip() if raw_sn.date else None,
                rating=sn_rating,
                quote=q_text,
                url=_match_source_url_for_platform(raw_sn.platform, sources),
            )
        )

    return SupplierReputation(
        sentiment=parsed.sentiment,
        rating_estimate=round(rating_val, 1) if rating_val is not None else None,
        summary=(parsed.summary or "").strip()
        or "Отзывы найдены в открытых источниках",
        pros=[p.strip() for p in parsed.pros if isinstance(p, str) and p.strip()][:3],
        cons=[c.strip() for c in parsed.cons if isinstance(c, str) and c.strip()][:3],
        snippets=snippets,
        sources=sources[:5],
        checked_at=now,
    )


def default_review_headers() -> dict[str, str]:
    """Expose standard browser headers for callers constructing a standalone httpx client."""
    return dict(DEFAULT_HEADERS)
