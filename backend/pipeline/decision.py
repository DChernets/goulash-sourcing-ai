"""AI decision support via Gemini 3.8 Flash: supplier comparison and RFQ drafting."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import UTC, datetime
from typing import Literal

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from backend.schemas import (
    CompareResponse,
    RfqResponse,
    SupplierCard,
    SupplierCompareNote,
)

TRANSIENT_GENAI_CODES = {429, 500, 502, 503, 504}


class DecisionServiceUnavailableError(RuntimeError):
    """Raised when Gemini remains temporarily unavailable after retries."""


async def call_genai_with_retry(
    genai_client: genai.Client,
    *,
    model: str,
    contents: str,
    config: types.GenerateContentConfig,
    max_attempts: int = 3,
):
    """Call Gemini generate_content with short backoff on transient 429/5xx overloads."""
    delays = (0.8, 2.0)
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return await genai_client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except genai_errors.APIError as exc:
            last_exc = exc
            if exc.code in TRANSIENT_GENAI_CODES and attempt + 1 < max_attempts:
                await asyncio.sleep(delays[min(attempt, len(delays) - 1)])
                continue
            if exc.code in TRANSIENT_GENAI_CODES:
                raise DecisionServiceUnavailableError(
                    f"ИИ-сервис временно перегружен ({exc.code}). "
                    "Повторите попытку через пару секунд."
                ) from exc
            raise
    raise DecisionServiceUnavailableError(
        "ИИ-сервис временно недоступен. Повторите попытку."
    ) from last_exc


class _CompareNoteRaw(BaseModel):
    supplier_id: str
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    best_for: str = ""


class _CompareVerdictRaw(BaseModel):
    recommended_supplier_id: str
    recommendation_headline: str
    recommendation_reasoning: str
    per_supplier_notes: list[_CompareNoteRaw] = Field(default_factory=list)
    checklist_before_order: list[str] = Field(default_factory=list)


class _RfqDraftRaw(BaseModel):
    subject: str | None = None
    message: str


def _summarize_supplier_for_prompt(s: SupplierCard) -> dict:
    return {
        "id": s.id,
        "company_name": s.company_name,
        "supplier_type": s.supplier_type,
        "score": s.score,
        "regions": s.city_or_regions,
        "phones": s.phones,
        "emails": s.emails,
        "messengers": s.messengers,
        "min_order": s.min_order or "не указан",
        "price_info": s.price_info or "не указана",
        "delivery_terms": s.delivery_terms or "не указаны",
        "certificates": s.certificates_and_compliance,
        "dadata": (
            {
                "short_name": s.dadata.short_name,
                "inn": s.dadata.inn,
                "status": s.dadata.status,
                "age_years": s.dadata.age_years,
                "okved": s.dadata.okved,
            }
            if s.dadata
            else None
        ),
        "risk_flags": s.score_breakdown.risk_flags,
        "reputation": (
            {
                "sentiment": s.reputation.sentiment,
                "rating_estimate": s.reputation.rating_estimate,
                "summary": s.reputation.summary,
                "cons": s.reputation.cons,
            }
            if s.reputation and s.reputation.sentiment != "not_found"
            else None
        ),
        "summary": s.product_assortment_summary,
    }


ANIMAL_ORIGIN_KEYWORDS = (
    "мяс",
    "рыб",
    "лосос",
    "семг",
    "форел",
    "сыр",
    "моцарел",
    "молоч",
    "птиц",
    "куриц",
    "индей",
    "морепрод",
    "кревет",
    "икр",
    "сливк",
    "масл",
    "творог",
    "колбас",
    "полуфабрикат",
    "говядин",
    "свинин",
    "яйц",
)


def is_animal_origin_category(category: str) -> bool:
    """Return True if category likely requires veterinary Mercury/VSD compliance."""
    low = category.lower()
    return any(kw in low for kw in ANIMAL_ORIGIN_KEYWORDS)


def compute_missing_fields(
    supplier: SupplierCard, city: str, category: str = ""
) -> list[str]:
    """Deterministically list procurement fields missing on a supplier card."""
    missing: list[str] = []
    if not supplier.price_info:
        missing.append("актуальный прайс-лист с ценами для HoReCa")
    if not supplier.min_order:
        missing.append("минимальный объём/сумма заказа (MOQ)")
    if not supplier.delivery_terms:
        missing.append(f"условия и график доставки в г. {city}")
    if not supplier.certificates_and_compliance:
        if is_animal_origin_category(category):
            missing.append("наличие деклараций/сертификатов, Меркурий/ВСД и ЭДО")
        else:
            missing.append("наличие сертификатов/деклараций соответствия и ЭДО")
    if not supplier.inn and not supplier.dadata:
        missing.append("реквизиты/ИНН юрлица для договора")
    return missing


async def compare_suppliers(
    genai_client: genai.Client,
    model: str,
    search_id: str,
    suppliers: list[SupplierCard],
    category: str,
    city: str,
    requirements: list[str],
) -> CompareResponse:
    """Generate a side-by-side decision verdict for 2 to 4 selected suppliers."""
    cards_payload = [_summarize_supplier_for_prompt(s) for s in suppliers]
    req_text = ", ".join(requirements) if requirements else "стандартные HoReCa"

    prompt = (
        "Ты опытный директор по закупкам сети ресторанов доставки (FoodTech).\n"
        f"Задача: выбрать лучшего поставщика для первой связи по запросу "
        f"\"{category}\" в г. {city}.\n"
        f"Требования закупщика: {req_text}.\n\n"
        "СТРОГИЕ ПРАВИЛА:\n"
        "1. Опирайся ТОЛЬКО на данные из карточек ниже; не выдумывай цены, скидки и условия.\n"
        "2. Пиши кратко, по делу, живым языком практика. Используй только обычный дефис \"-\" "
        "(не длинное тире) и прямые кавычки \"...\".\n"
        "3. recommended_supplier_id должен совпадать с одним из переданных id.\n"
        "4. В checklist_before_order дай 3-5 конкретных вопросов/проверок до первой отгрузки.\n\n"
        f"КАРТОЧКИ ПОСТАВЩИКОВ:\n{cards_payload}"
    )

    resp = await call_genai_with_retry(
        genai_client,
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=_CompareVerdictRaw,
        ),
    )
    raw = _CompareVerdictRaw.model_validate_json(resp.text)

    by_id = {s.id: s for s in suppliers}
    rec_id = raw.recommended_supplier_id
    if rec_id not in by_id:
        rec_id = max(suppliers, key=lambda s: s.score).id

    notes: list[SupplierCompareNote] = []
    for n in raw.per_supplier_notes:
        if n.supplier_id in by_id:
            notes.append(
                SupplierCompareNote(
                    supplier_id=n.supplier_id,
                    company_name=by_id[n.supplier_id].company_name,
                    strengths=n.strengths,
                    gaps=n.gaps,
                    best_for=n.best_for,
                )
            )

    return CompareResponse(
        id=uuid.uuid4().hex[:12],
        search_id=search_id,
        supplier_ids=[s.id for s in suppliers],
        recommended_supplier_id=rec_id,
        recommendation_headline=raw.recommendation_headline,
        recommendation_reasoning=raw.recommendation_reasoning,
        per_supplier_notes=notes,
        checklist_before_order=raw.checklist_before_order,
        created_at=datetime.now(UTC),
    )


def strip_template_placeholders(text: str) -> str:
    """Guarantee zero square-bracket template placeholders remain in generated outreach."""
    cleaned = re.sub(r"\[[^\]]{1,100}\]", "", text)
    cleaned = re.sub(r"[ \t]*-[ \t]*([.,!?;:])", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"[ \t]+([.,!?;:])", r"\1", cleaned)
    lines = [ln.rstrip() for ln in cleaned.splitlines()]
    joined = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


async def generate_rfq(
    genai_client: genai.Client,
    model: str,
    supplier: SupplierCard,
    category: str,
    city: str,
    channel: Literal["telegram", "email"],
    custom_requirements: list[str] | None = None,
    company_name: str = "",
    volume_and_frequency: str = "",
    delivery_address: str = "",
) -> RfqResponse:
    """Draft a concise B2B RFQ message asking specifically for missing procurement fields."""
    missing = compute_missing_fields(supplier, city, category=category)
    extra_reqs = [r.strip() for r in (custom_requirements or []) if r.strip()]

    buyer_company = company_name.strip()
    volume_text = volume_and_frequency.strip()
    address_text = delivery_address.strip()

    company_line = (
        f"Представься от имени компании: \"{buyer_company}\"."
        if buyer_company
        else "Представься кратко как сеть ресторанов доставки (HoReCa)."
    )
    volume_line = (
        f"Укажи планируемый объём и периодичность: \"{volume_text}\"."
        if volume_text
        else (
            "Про объём напиши нейтрально одной фразой без скобок: "
            "\"планируем регулярные оптовые закупки, объём и график согласуем "
            "после изучения прайса\"."
        )
    )
    delivery_target = address_text or city

    channel_hint = (
        "Короткое сообщение для Telegram/WhatsApp (3-6 строк, без темы письма, "
        "удобно читать с телефона)."
        if channel == "telegram"
        else "Деловое письмо на email (с темой письма subject и кратким структурированным телом)."
    )

    prompt = (
        "Ты закупщик в сегменте HoReCa и ресторанов доставки. "
        "Напиши готовый к отправке запрос коммерческого предложения (RFQ) поставщику.\n"
        f"Поставщик: {supplier.company_name} ({supplier.domain}).\n"
        f"Товар: \"{category}\", город/адрес доставки: {delivery_target}.\n"
        f"{company_line}\n"
        f"{volume_line}\n"
        f"Формат: {channel_hint}\n"
        f"Что уже известно с сайта: цена={supplier.price_info or 'нет'}, "
        f"MOQ={supplier.min_order or 'нет'}, доставка={supplier.delivery_terms or 'нет'}.\n"
        f"ЧТО НУЖНО УТОЧНИТЬ (спроси именно это, не спрашивай то, что уже известно): "
        f"{', '.join(missing) if missing else 'актуальное наличие и сроки ближайшей поставки'}.\n"
        f"Дополнительные требования: {', '.join(extra_reqs) if extra_reqs else 'нет'}.\n\n"
        "СТРОГИЕ ПРАВИЛА СТИЛЯ:\n"
        "- Живой, деловой русский язык без канцелярита "
        "(\"доброго времени суток\", \"выражаем почтение\" запрещены).\n"
        "- Используй только обычный дефис \"-\" и прямые кавычки \"...\".\n"
        "- Не придумывай вымышленное имя отправителя (вроде 'Меня зовут Сергей').\n"
        "- Упоминай Меркурий/ВСД только для продукции животного происхождения "
        "(мясо, рыба, молочная продукция/сыр), НЕ упоминай их для упаковки или бакалеи.\n"
        "- НИКОГДА не оставляй квадратные скобки [...] или заглушки вроде [указать объём]. "
        "Текст должен быть полностью готов к немедленной отправке."
    )

    resp = await call_genai_with_retry(
        genai_client,
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=_RfqDraftRaw,
        ),
    )
    raw = _RfqDraftRaw.model_validate_json(resp.text)

    cleaned_subject = strip_template_placeholders(raw.subject) if raw.subject else None
    cleaned_message = strip_template_placeholders(raw.message)

    return RfqResponse(
        supplier_id=supplier.id,
        channel=channel,
        subject=cleaned_subject if channel == "email" else None,
        message=cleaned_message,
        missing_fields=missing,
    )
