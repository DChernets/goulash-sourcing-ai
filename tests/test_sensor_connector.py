"""Unit tests for SensorTelegramConnector (stemming, sell-side extraction, validation)."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.config import Settings, build_genai_client
from backend.connectors.sensor_telegram import (
    SensorTelegramConnector,
    _TelegramOfferBatch,
    _TelegramOfferItem,
    derive_query_stems,
)
from backend.pipeline.extractor import ExtractedEvidenceQuoteRaw


def test_build_genai_client_with_proxy() -> None:
    cfg = Settings(gemini_api_key="test-key", gemini_proxy_url="http://127.0.0.1:8888")
    client = build_genai_client(cfg)
    assert client is not None


def test_derive_query_stems() -> None:
    stems = derive_query_stems("лосось охлажденный оптом для ресторанов")
    assert "лосос" in stems
    assert "охлажденны" in stems
    assert "оптом" not in stems
    assert "для" not in stems


@pytest.mark.asyncio
async def test_sensor_connector_disabled_returns_empty() -> None:
    conn = SensorTelegramConnector(database_url="", genai_client=MagicMock())
    cards, scanned, errors = await conn.discover_suppliers("s1", "сыр", "Москва", [])
    assert conn.enabled is False
    assert cards == []
    assert scanned == 0
    assert errors == []


@pytest.mark.asyncio
async def test_sensor_extract_validates_sell_offers_and_rejects_fabricated_inn() -> None:
    sample_rows = [
        {
            "id": 101,
            "chat_id": -1001540310869,
            "chat_username": "optlist_chat",
            "group_title": "ОптЛист",
            "message_id": 1004131,
            "message_link": "https://t.me/optlist_chat/1004131",
            "text": (
                "ООО «Атлант»: опт мяса и форели с доставкой по РФ. "
                "Минимальный заказ от 500 кг, цена от 420 ₽/кг. "
                "Полный пакет документов: Меркурий и ВСД. Телефон +7 999 123-45-67."
            ),
            "message_datetime": datetime(2026, 12, 7, 9, 0, 0),
            "author_username": "atlant_sales",
            "author_display_name": "Тимофей",
            "author_bio": None,
            "is_verified_lead": True,
        },
        {
            "id": 102,
            "chat_id": -1001540310869,
            "chat_username": "optlist_chat",
            "group_title": "ОптЛист",
            "message_id": 1004132,
            "message_link": "https://t.me/optlist_chat/1004132",
            "text": "Скупаем рыбу и мясо оптом в больших объемах.",
            "message_datetime": datetime(2026, 12, 7, 9, 1, 0),
            "author_username": "buyer_only",
            "author_display_name": "Покупатель",
            "author_bio": None,
            "is_verified_lead": False,
        },
    ]

    mock_batch = _TelegramOfferBatch(
        offers=[
            _TelegramOfferItem(
                post_id=101,
                company_name="Атлант",
                legal_name="ООО «Атлант»",
                inn="7707449675",  # valid checksum, NOT present in TG post -> must be dropped
                is_relevant_supplier=True,
                supplier_type="manufacturer",
                city_or_regions=["РФ"],
                phones=["+7 999 123-45-67"],
                emails=[],
                messengers=[],
                min_order="от 500 кг",
                price_info="от 420 ₽/кг",
                delivery_terms="доставка по РФ",
                certificates_and_compliance=["Меркурий", "ВСД"],
                product_assortment_summary="Опт мяса и форели",
                evidence_quotes=[
                    ExtractedEvidenceQuoteRaw(
                        field="price_info",
                        quote="цена от 420 ₽/кг",
                        source_url="https://t.me/optlist_chat/1004131",
                    )
                ],
            ),
            _TelegramOfferItem(
                post_id=102,
                company_name="Покупатель",
                is_relevant_supplier=False,
                supplier_type="other",
            ),
        ]
    )

    mock_genai = MagicMock()
    mock_genai.aio.models.generate_content = AsyncMock(
        return_value=SimpleNamespace(text=mock_batch.model_dump_json())
    )

    connector = SensorTelegramConnector(
        database_url="postgresql://user:pass@localhost:5432/sensor",
        genai_client=mock_genai,
    )
    cards = await connector.extract_offers_from_rows(
        rows=sample_rows,
        search_id="s_test",
        category="рыба форель оптом",
        city="Москва",
        requirements=["Меркурий"],
    )

    assert len(cards) == 1
    card = cards[0]
    assert card.source_type == "sensor"
    assert card.source_label == "Telegram · Sensor Лид (@optlist_chat)"
    assert card.source_url == "https://t.me/optlist_chat/1004131"
    assert card.inn is None  # fabricated INN dropped by code guard
    assert card.phones == ["+7 (999) 123-45-67"]
    assert "https://t.me/atlant_sales" in card.messengers
    assert card.evidence_quotes[0].verified is True
    assert card.score > 50
