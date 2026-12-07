"""Unit tests for RFQ missing-fields logic and category awareness."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.pipeline.decision import (
    compute_missing_fields,
    generate_rfq,
    strip_template_placeholders,
)
from backend.pipeline.scorer import score_supplier
from backend.schemas import SupplierCard


def _make_card() -> SupplierCard:
    bd = score_supplier(
        "manufacturer",
        "Москва",
        ["Москва"],
        ["+7 (495) 111-22-33"],
        [],
        [],
        "По Москве за 1 день",
        None,
        None,
        [],
        None,
    )
    return SupplierCard(
        id="c1",
        search_id="s1",
        source_type="web",
        source_label="Web",
        source_url="https://example.ru",
        domain="example.ru",
        company_name="ТестПак",
        supplier_type="manufacturer",
        delivery_terms="По Москве за 1 день",
        score=bd.total,
        score_breakdown=bd,
        scraped_at=datetime.now(UTC),
    )


def test_missing_fields_packaging_excludes_mercury() -> None:
    card = _make_card()
    missing = compute_missing_fields(card, "Москва", category="упаковка для суши оптом")
    joined = " ".join(missing)
    assert "Меркурий" not in joined
    assert "ЭДО" in joined
    assert all("доставки" not in m for m in missing)


def test_missing_fields_fish_includes_mercury() -> None:
    card = _make_card()
    missing = compute_missing_fields(
        card, "Казань", category="лосось охлажденный оптом для ресторанов"
    )
    joined = " ".join(missing)
    assert "Меркурий/ВСД" in joined


def test_strip_template_placeholders() -> None:
    raw = "Добрый день!\nПланируем закупки - [указать объём/периодичность].\nПришлите прайс."
    cleaned = strip_template_placeholders(raw)
    assert "[" not in cleaned
    assert "]" not in cleaned
    assert "Пришлите прайс." in cleaned


@pytest.mark.asyncio
async def test_generate_rfq_injects_variables_and_strips_brackets() -> None:
    card = _make_card()
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        return_value=SimpleNamespace(
            text=(
                '{"subject": null, "message": "Здравствуйте! Мы Сеть Гурман, '
                'объём от 120 кг/мес [доп уточнение]. Пришлите прайс."}'
            )
        )
    )
    res = await generate_rfq(
        genai_client=mock_client,
        model="gemini-3.8-flash",
        supplier=card,
        category="упаковка",
        city="Москва",
        channel="telegram",
        custom_requirements=["отсрочка 14 дней"],
        company_name="Сеть Гурман",
        volume_and_frequency="120 кг/мес",
        delivery_address="г. Москва, ул. Тверская, 10",
    )
    assert "[" not in res.message
    assert "Сеть Гурман" in res.message
    prompt_sent = mock_client.aio.models.generate_content.call_args.kwargs["contents"]
    assert "Сеть Гурман" in prompt_sent
    assert "120 кг/мес" in prompt_sent
    assert "ул. Тверская, 10" in prompt_sent
