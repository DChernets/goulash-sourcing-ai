"""Grounded web reviews and reputation collector via Russian review platforms."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime

import httpx
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from backend.connectors.web_discovery import DEFAULT_HEADERS, resolve_redirect_url
from backend.pipeline.decision import call_genai_with_retry
from backend.schemas import ReviewSentiment, ReviewSource, SupplierCard, SupplierReputation


class _ReputationRaw(BaseModel):
    sentiment: ReviewSentiment = "not_found"
    rating_estimate: float | None = None
    summary: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)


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
    """Search public RU review sites via grounded Gemini Search and return verified sources."""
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
        "2. Если отзывов или упоминаний о репутации не найдено - ставь sentiment=\"not_found\", "
        "summary=\"Подтверждённых отзывов в открытых источниках не найдено\".\n"
        "3. Не выдумывай цифры рейтинга и не путай с однофамильными компаниями другой сферы.\n"
        "4. Используй только дефис \"-\" и прямые кавычки \"...\".\n\n"
        "Сначала в 2-3 коротких предложениях перечисли реально найденные факты и площадки отзывов, "
        "а в самом конце приложи блок ```json с полями:\n"
        "{\n"
        '  "sentiment": "positive" | "mixed" | "negative" | "not_found",\n'
        '  "rating_estimate": число от 1.0 до 5.0 или null,\n'
        '  "summary": "краткий вывод 1-2 предложения по реальным отзывам",\n'
        '  "pros": ["до 3 плюсов из отзывов"],\n'
        '  "cons": ["до 3 минусов или жалоб из отзывов"]\n'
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
        resolved_client = http_client
        resolved = await asyncio.gather(
            *[
                resolve_redirect_url(resolved_client, uri, title)
                for uri, title in chunk_entries[:8]
            ]
        )
        for item in resolved:
            if item.get("is_still_vertex"):
                continue
            final_url = (item.get("resolved_url") or "").strip()
            dom = (item.get("domain") or "").lower().removeprefix("www.")
            if not final_url or not dom:
                continue
            if own_dom and dom == own_dom:
                # Prefer third-party review/registry sources over supplier's own marketing page
                continue
            if final_url not in seen_urls:
                seen_urls.add(final_url)
                sources.append(
                    ReviewSource(
                        title=(item.get("title") or dom).strip() or dom,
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
            sources=sources[:5],
            checked_at=now,
        )

    rating_val = parsed.rating_estimate
    if rating_val is not None and not (1.0 <= rating_val <= 5.0):
        rating_val = None

    return SupplierReputation(
        sentiment=parsed.sentiment,
        rating_estimate=round(rating_val, 1) if rating_val is not None else None,
        summary=(parsed.summary or "").strip()
        or "Отзывы найдены в открытых источниках",
        pros=[p.strip() for p in parsed.pros if isinstance(p, str) and p.strip()][:3],
        cons=[c.strip() for c in parsed.cons if isinstance(c, str) and c.strip()][:3],
        sources=sources[:5],
        checked_at=now,
    )


def default_review_headers() -> dict[str, str]:
    """Expose standard browser headers for callers constructing a standalone httpx client."""
    return dict(DEFAULT_HEADERS)
