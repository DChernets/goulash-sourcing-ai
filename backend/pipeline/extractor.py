"""Structured supplier extraction via Gemini with strict grounding instructions."""

from __future__ import annotations

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from backend.schemas import SupplierType

SYSTEM_EXTRACTION_RULES = (
    "Ты аналитик закупок для HoReCa и ресторанов доставки. "
    "Извлеки структурированную карточку поставщика ТОЛЬКО из приведённого текста страниц сайта.\n"
    "СТРОГИЕ ПРАВИЛА:\n"
    "1. НИКОГДА не выдумывай значения. Если поля нет в тексте - ставь null или [].\n"
    "2. legal_name (ООО/ИП/АО) и inn (10/12 цифр) заполняй только если они явно есть в тексте.\n"
    "3. price_info - ТОЛЬКО конкретные цифры/диапазоны (например 'от 110 ₽/кг') "
    "или явное указание 'прайс по запросу' / 'цены на сайте'. НИКОГДА не пиши маркетинговую воду "
    "вроде 'выгодная оптовая цена' или 'гибкая ценовая политика'. Иначе - null.\n"
    "4. certificates_and_compliance - только если в тексте прямо упомянуты Меркурий, ВСД, "
    "Честный ЗНАК, ХАССП/HACCP, ISO 22000, FSSC 22000, ТР ТС, ГОСТ, ТУ, ЭДО.\n"
    "5. В evidence_quotes добавляй короткие ДОСЛОВНЫЕ цитаты из текста сайта и точный source_url "
    "страницы (из заголовков === PAGE: ... ===), подтверждающие поля "
    "(inn, legal_name, min_order, price_info, delivery_terms, certificates_and_compliance).\n"
    "6. Ставь is_relevant_supplier=false, если компания НЕ продаёт/не поставляет именно "
    "запрошенный товар (или это розница для физлиц, новостной/справочный сайт, биржа вакансий, "
    "либо поставщик находится в Украине / другой стране без работы по РФ)."
)


class ExtractedEvidenceQuoteRaw(BaseModel):
    """Raw evidence quote returned by LLM extraction."""

    field: str = Field(
        description=(
            "Field name: inn, legal_name, min_order, price_info, "
            "delivery_terms, or certificates_and_compliance"
        )
    )
    quote: str = Field(description="Short verbatim quote copied directly from page text")
    source_url: str = Field(description="Page URL from === PAGE: <url> === where quote appears")


class ExtractedSupplierRaw(BaseModel):
    """Unvalidated structured extraction emitted by Gemini."""

    company_name: str | None = None
    legal_name: str | None = None
    inn: str | None = None
    is_relevant_supplier: bool = True
    supplier_type: SupplierType = "other"
    city_or_regions: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    messengers: list[str] = Field(default_factory=list)
    min_order: str | None = None
    price_info: str | None = None
    delivery_terms: str | None = None
    certificates_and_compliance: list[str] = Field(default_factory=list)
    product_assortment_summary: str = ""
    evidence_quotes: list[ExtractedEvidenceQuoteRaw] = Field(default_factory=list)


async def extract_supplier_structured(
    genai_client: genai.Client,
    model: str,
    category: str,
    city: str,
    domain: str,
    context_text: str,
) -> tuple[ExtractedSupplierRaw | None, str | None]:
    """Extract structured supplier fields from crawled text using Gemini JSON schema."""
    user_content = (
        f"{SYSTEM_EXTRACTION_RULES}\n\n"
        f"Запрос пользователя: товар '{category}', город '{city}'.\n"
        f"Домен кандидата: {domain}.\n\n"
        f"ТЕКСТ САЙТА:\n{context_text}"
    )
    try:
        resp = await genai_client.aio.models.generate_content(
            model=model,
            contents=user_content,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=ExtractedSupplierRaw,
            ),
        )
        parsed = ExtractedSupplierRaw.model_validate_json(resp.text)
        return parsed, None
    except genai_errors.APIError as exc:
        return None, f"Gemini APIError {exc.code}: {exc.message}"
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
