"""Telegram wholesale supplier discovery via Sensor read-only PostgreSQL view."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

import asyncpg
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from backend.pipeline.crawler import PHONE_RE
from backend.pipeline.extractor import ExtractedEvidenceQuoteRaw, ExtractedSupplierRaw
from backend.pipeline.scorer import score_supplier
from backend.pipeline.validators import validate_and_clean_extraction
from backend.schemas import SupplierCard, SupplierType

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
TG_LINK_RE = re.compile(r"(?:https?://)?(?:t\.me|telegram\.me)/[A-Za-z0-9_]{4,}")
WA_LINK_RE = re.compile(r"(?:https?://)?wa\.me/\d{7,15}")

SEARCH_STOP_WORDS = {
    "оптом",
    "для",
    "ресторанов",
    "кафе",
    "доставки",
    "купить",
    "поставщики",
    "поставщик",
    "продуктов",
    "питания",
    "horeca",
}


class _SearchStems(BaseModel):
    stems: list[str] = Field(
        default_factory=list,
        description="5 to 8 short Russian lowercase root stems for SQL LIKE search",
    )


class _TelegramOfferItem(ExtractedSupplierRaw):
    post_id: int = Field(description="Exact numeric post_id from [POST_ID: N] header")


class _TelegramOfferBatch(BaseModel):
    offers: list[_TelegramOfferItem] = Field(default_factory=list)


def derive_query_stems(category: str) -> list[str]:
    """Derive deterministic Russian keyword stems from query category."""
    tokens = re.findall(r"[a-zа-яё0-9]{4,}", category.lower().replace("ё", "е"))
    stems: list[str] = []
    for tok in tokens:
        if tok in SEARCH_STOP_WORDS:
            continue
        stem = tok[:-1] if len(tok) >= 5 else tok
        if len(stem) >= 3 and stem not in stems:
            stems.append(stem)
    return stems


def _extract_regex_contacts(
    text: str, author_username: str | None
) -> tuple[list[str], list[str], list[str]]:
    phones = [p.strip() for p in PHONE_RE.findall(text)]
    emails = [e.strip() for e in EMAIL_RE.findall(text)]
    messengers = [m.strip() for m in TG_LINK_RE.findall(text)] + [
        w.strip() for w in WA_LINK_RE.findall(text)
    ]
    if author_username:
        clean_user = author_username.lstrip("@").strip()
        if clean_user:
            messengers.insert(0, f"https://t.me/{clean_user}")
    return (
        list(dict.fromkeys(phones)),
        list(dict.fromkeys(emails)),
        list(dict.fromkeys(messengers)),
    )


class SensorTelegramConnector:
    """Queries Sensor's monitored wholesale Telegram chats and extracts sell-side offers."""

    def __init__(
        self,
        database_url: str,
        genai_client: genai.Client,
        model: str = "gemini-3.5-flash-lite",
        max_offers: int = 5,
    ) -> None:
        self.database_url = database_url.strip()
        self.genai_client = genai_client
        self.model = model
        self.max_offers = max_offers

    @property
    def enabled(self) -> bool:
        return bool(self.database_url)

    async def expand_search_stems(self, category: str) -> list[str]:
        """Expand category into 5-8 clean lowercase stems via Gemini plus deterministic roots."""
        base_stems = derive_query_stems(category)
        prompt = (
            f"Для поиска оптовых предложений поставщиков в Telegram-чатах "
            f"по запросу \"{category}\" "
            "подбери 5-8 коротких русских корней слов (основы в нижнем регистре без окончаний, "
            "например 'моцарел', 'сыр', 'лосос', 'семг', 'рыб', 'упаков', 'контейнер', 'коробк'). "
            "НЕ включай общие слова вроде 'оптом', 'купить', 'доставка', 'цена'."
        )
        resp = await self.genai_client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=_SearchStems,
            ),
        )
        parsed = _SearchStems.model_validate_json(resp.text)
        llm_stems = [
            s.strip().lower().replace("ё", "е")
            for s in parsed.stems
            if len(s.strip()) >= 3
        ]

        merged = list(dict.fromkeys([*base_stems, *llm_stems]))[:10]
        return merged or base_stems

    async def fetch_candidate_rows(self, stems: list[str], limit: int = 45) -> list[dict[str, Any]]:
        """Query Sensor's least-privilege view `public.v_goulash_food_offers`."""
        if not self.enabled or not stems:
            return []

        patterns = [f"%{s.lower()}%" for s in stems]
        sql = """
            SELECT id, chat_id, chat_username, group_title, message_id, message_link,
                   text, message_datetime, author_username, author_display_name, author_bio,
                   is_verified_lead
            FROM public.v_goulash_food_offers
            WHERE length(text) >= 50
              AND lower(replace(text, 'ё', 'е')) LIKE ANY($1::text[])
            ORDER BY is_verified_lead DESC, message_datetime DESC
            LIMIT $2
        """
        conn = await asyncpg.connect(self.database_url, timeout=8.0)
        try:
            rows = await conn.fetch(sql, patterns, limit)
            return [dict(r) for r in rows]
        finally:
            await conn.close()

    async def extract_offers_from_rows(
        self,
        rows: list[dict[str, Any]],
        search_id: str,
        category: str,
        city: str,
        requirements: list[str],
    ) -> list[SupplierCard]:
        """Extract and validate genuine sell-side HoReCa supplier offers from TG rows."""
        if not rows:
            return []

        rows_by_id = {int(r["id"]): r for r in rows}
        posts_block: list[str] = []
        for r in rows:
            chat_u = r.get("chat_username") or ""
            author_u = f"@{r['author_username']}" if r.get("author_username") else "-"
            author_name = r.get("author_display_name") or "-"
            lead_tag = " [VERIFIED_SUPPLIER_LEAD]" if r.get("is_verified_lead") else ""
            snippet = (r.get("text") or "")[:1800]
            posts_block.append(
                f"[POST_ID: {r['id']}]{lead_tag} Chat: @{chat_u} ({r.get('group_title') or ''}) | "
                f"Author: {author_name} ({author_u}) | Date: {r.get('message_datetime')}\n"
                f"{snippet}"
            )

        prompt = (
            "Ты аналитик закупок для HoReCa. Из списка сообщений из оптовых Telegram-чатов "
            f"выбери до {self.max_offers} реальных ПРЕДЛОЖЕНИЙ ПРОДАЖИ/ПОСТАВКИ от поставщиков "
            f"или производителей по запросу: товар \"{category}\", город \"{city}\".\n"
            "СТРОГИЕ ПРАВИЛА:\n"
            "1. БЕРИ ТОЛЬКО продающие посты от поставщиков "
            "(\"предлагаем\", \"в наличии\", \"прайс\", "
            "\"производство\", \"отгрузка\", \"поставки\").\n"
            "2. ЖЁСТКО ОТСЕКАЙ посты о покупке (\"куплю\", \"скупаем\", \"ищу поставщика\"), "
            "вакансии, рекламу курсов и непрофильные товары (одежда, авто, химия).\n"
            "3. НИКОГДА не выдумывай поля (ИНН, цены, MOQ, сертификаты) - "
            "ставь null/[], если их нет в посте.\n"
            "4. В post_id укажи точный номер из [POST_ID: N], а в evidence_quotes - "
            "короткие дословные цитаты прямо из текста этого поста.\n\n"
            + "\n\n---\n\n".join(posts_block)
        )

        resp = await self.genai_client.aio.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=_TelegramOfferBatch,
            ),
        )
        batch = _TelegramOfferBatch.model_validate_json(resp.text)

        cards: list[SupplierCard] = []
        seen_post_ids: set[int] = set()
        for item in batch.offers:
            if item.post_id in seen_post_ids or item.post_id not in rows_by_id:
                continue
            if not item.is_relevant_supplier:
                continue
            seen_post_ids.add(item.post_id)

            row = rows_by_id[item.post_id]
            chat_username = (row.get("chat_username") or "").lstrip("@")
            msg_link = row.get("message_link") or (
                f"https://t.me/{chat_username}/{row['message_id']}" if chat_username else "https://t.me"
            )
            domain = (
                f"t.me/{chat_username}"
                if chat_username
                else f"t.me/c/{abs(int(row['chat_id']))}"
            )
            is_lead = bool(row.get("is_verified_lead"))
            source_label = (
                f"Telegram · Sensor (@{chat_username})"
                if chat_username
                else "Telegram · Sensor"
            )
            if is_lead and chat_username:
                source_label = f"Telegram · Sensor Лид (@{chat_username})"

            full_text = "\n".join(
                part
                for part in (
                    row.get("text") or "",
                    row.get("author_display_name") or "",
                    row.get("author_bio") or "",
                )
                if part
            )
            rx_phones, rx_emails, rx_messengers = _extract_regex_contacts(
                full_text, row.get("author_username")
            )

            raw_ext = ExtractedSupplierRaw(
                company_name=(
                    item.company_name or row.get("author_display_name") or f"@{chat_username}"
                ),
                legal_name=item.legal_name,
                inn=item.inn,
                is_relevant_supplier=True,
                supplier_type=item.supplier_type,
                city_or_regions=item.city_or_regions,
                phones=item.phones,
                emails=item.emails,
                messengers=item.messengers,
                min_order=item.min_order,
                price_info=item.price_info,
                delivery_terms=item.delivery_terms,
                certificates_and_compliance=item.certificates_and_compliance,
                product_assortment_summary=item.product_assortment_summary,
                evidence_quotes=[
                    ExtractedEvidenceQuoteRaw(
                        field=eq.field,
                        quote=eq.quote,
                        source_url=msg_link,
                    )
                    for eq in item.evidence_quotes
                ],
            )
            cleaned = validate_and_clean_extraction(
                raw=raw_ext,
                full_source_text=full_text,
                base_url=msg_link,
                domain=domain,
                dom_phones=rx_phones,
                dom_emails=rx_emails,
                dom_messengers=rx_messengers,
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
            msg_dt = row.get("message_datetime")
            if isinstance(msg_dt, datetime):
                scraped_at = msg_dt if msg_dt.tzinfo else msg_dt.replace(tzinfo=UTC)
            else:
                scraped_at = datetime.now(UTC)

            cards.append(
                SupplierCard(
                    id=uuid.uuid4().hex[:12],
                    search_id=search_id,
                    source_type="sensor",
                    source_label=source_label,
                    source_url=msg_link,
                    domain=domain,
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
                    scraped_at=scraped_at,
                    fetch_status="ok",
                    subpages_crawled=0,
                )
            )
            if len(cards) >= self.max_offers:
                break

        return cards

    async def discover_suppliers(
        self,
        search_id: str,
        category: str,
        city: str,
        requirements: list[str],
    ) -> tuple[list[SupplierCard], int, list[str]]:
        """Run stem expansion -> Sensor Postgres query -> structured extraction -> cards."""
        if not self.enabled:
            return [], 0, []
        try:
            stems = await self.expand_search_stems(category)
            rows = await self.fetch_candidate_rows(stems, limit=45)
            cards = await self.extract_offers_from_rows(
                rows=rows,
                search_id=search_id,
                category=category,
                city=city,
                requirements=requirements,
            )
            return cards, len(rows), []
        except Exception as exc:
            return [], 0, [f"Sensor connector error: {type(exc).__name__}: {exc}"]
