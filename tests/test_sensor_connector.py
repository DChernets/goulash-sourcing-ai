"""Unit tests for SensorTelegramConnector (stemming, sell-side extraction, validation)."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.config import Settings, build_genai_client
from backend.connectors.sensor_telegram import (
    SensorTelegramConnector,
    _OfferRelevanceBatch,
    _OfferRelevanceCheck,
    _SearchStems,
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


@pytest.mark.asyncio
async def test_sensor_rejects_ukraine_and_enforces_region_binding() -> None:
    rows = [
        {
            "id": 201,
            "chat_id": -1001,
            "chat_username": "ukr_opt",
            "group_title": "Опт Продукты Киев",
            "message_id": 1,
            "message_link": "https://t.me/ukr_opt/1",
            "text": (
                "Продам лосось оптом со склада в Киеве, цена 450 грн/кг, "
                "звоните +380 67 111 22 33."
            ),
            "message_datetime": datetime(2026, 12, 7, 10, 0, 0),
            "author_username": "kiev_fish",
            "author_display_name": "КиевРыба",
            "author_bio": "zakaz.ua",
            "is_verified_lead": True,
        },
        {
            "id": 202,
            "chat_id": -1002,
            "chat_username": "ru_opt",
            "group_title": "ОптЛист РФ",
            "message_id": 2,
            "message_link": "https://t.me/ru_opt/2",
            "text": "Свежий лосось оптом! Самовывоз Краснодар, без доставки в другие города.",
            "message_datetime": datetime(2026, 12, 7, 10, 1, 0),
            "author_username": "krd_only",
            "author_display_name": "ЮгРыба",
            "author_bio": None,
            "is_verified_lead": False,
        },
        {
            "id": 203,
            "chat_id": -1002,
            "chat_username": "ru_opt",
            "group_title": "ОптЛист РФ",
            "message_id": 3,
            "message_link": "https://t.me/ru_opt/3",
            "text": "Лосось охлажденный оптом в наличии, прайс по запросу.",
            "message_datetime": datetime(2026, 12, 7, 10, 2, 0),
            "author_username": "no_region",
            "author_display_name": "БезРегиона",
            "author_bio": None,
            "is_verified_lead": False,
        },
        {
            "id": 204,
            "chat_id": -1003,
            "chat_username": "ekb_horeca",
            "group_title": "HoReCa Екатеринбург Поставщики",
            "message_id": 4,
            "message_link": "https://t.me/ekb_horeca/4",
            "text": (
                "Поставляем охлажденный лосось по Екатеринбургу и Свердловской области, "
                "от 980 ₽/кг."
            ),
            "message_datetime": datetime(2026, 12, 7, 10, 3, 0),
            "author_username": "ural_fish",
            "author_display_name": "УралФиш",
            "author_bio": None,
            "is_verified_lead": True,
        },
        {
            "id": 205,
            "chat_id": -1002,
            "chat_username": "ru_opt",
            "group_title": "ОптЛист РФ",
            "message_id": 5,
            "message_link": "https://t.me/ru_opt/5",
            "text": "Лосось оптом из Мурманска, отправка ТК по всей России от 100 кг, 920 ₽/кг.",
            "message_datetime": datetime(2026, 12, 7, 10, 4, 0),
            "author_username": "murman_opt",
            "author_display_name": "МурманОпт",
            "author_bio": None,
            "is_verified_lead": False,
        },
    ]

    # Even if a Ukrainian post slipped through or LLM returned all items, deterministic guards drop
    # UA, other-city-only (202), and unknown-region (203), keeping local (204) before RF (205).
    mock_batch = _TelegramOfferBatch(
        offers=[
            _TelegramOfferItem(
                post_id=202,
                company_name="ЮгРыба",
                is_relevant_supplier=True,
                supplier_type="wholesaler",
                city_or_regions=["Краснодар"],
                delivery_terms="Только самовывоз Краснодар",
            ),
            _TelegramOfferItem(
                post_id=203,
                company_name="БезРегиона",
                is_relevant_supplier=True,
                supplier_type="wholesaler",
                city_or_regions=["не указано"],
            ),
            _TelegramOfferItem(
                post_id=205,
                company_name="МурманОпт",
                is_relevant_supplier=True,
                supplier_type="wholesaler",
                city_or_regions=["Мурманск", "РФ"],
                price_info="920 ₽/кг",
                delivery_terms="отправка ТК по всей России",
            ),
            _TelegramOfferItem(
                post_id=204,
                company_name="УралФиш",
                is_relevant_supplier=True,
                supplier_type="distributor",
                city_or_regions=["Екатеринбург", "Свердловская область"],
                price_info="от 980 ₽/кг",
                delivery_terms="доставка по Екатеринбургу и Свердловской области",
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

    # Row 201 (Ukraine) must not even be sent to Gemini
    cards = await connector.extract_offers_from_rows(
        rows=rows,
        search_id="s_ekb",
        category="лосось оптом",
        city="Екатеринбург",
        requirements=[],
    )
    sent_prompt = mock_genai.aio.models.generate_content.call_args.kwargs["contents"]
    assert "[POST_ID: 201]" not in sent_prompt
    assert "КиевРыба" not in sent_prompt
    assert "+380 67 111 22 33" not in sent_prompt

    assert [c.company_name for c in cards] == ["УралФиш", "МурманОпт"]
    assert cards[0].score_breakdown.region_match == "local"
    assert cards[1].score_breakdown.region_match == "federal"


@pytest.mark.asyncio
async def test_sensor_discover_runs_second_llm_relevance_audit_and_drops_noise() -> None:
    rows = [
        {
            "id": 301,
            "chat_id": -1001,
            "chat_username": "optlist_chat",
            "group_title": "ОптЛист",
            "message_id": 10,
            "message_link": "https://t.me/optlist_chat/10",
            "text": "Парфюмерия оптом, эфирные масла в ассортименте, склад Москва.",
            "message_datetime": datetime(2026, 12, 8, 9, 0, 0),
            "author_username": "perfume_seller",
            "author_display_name": "АромаОпт",
            "author_bio": None,
            "is_verified_lead": True,
        },
        {
            "id": 302,
            "chat_id": -1001,
            "chat_username": "optlist_chat",
            "group_title": "ОптЛист",
            "message_id": 11,
            "message_link": "https://t.me/optlist_chat/11",
            "text": (
                "Моторное и техническое масло оптом со склада в Москве, "
                "доставка по РФ, от 200 л."
            ),
            "message_datetime": datetime(2026, 12, 8, 9, 1, 0),
            "author_username": "auto_oil",
            "author_display_name": "АвтоОйл",
            "author_bio": None,
            "is_verified_lead": False,
        },
        {
            "id": 303,
            "chat_id": -1001,
            "chat_username": "optlist_chat",
            "group_title": "ОптЛист",
            "message_id": 12,
            "message_link": "https://t.me/optlist_chat/12",
            "text": (
                "Масло сливочное 82,5% ГОСТ монолит 20 кг для HoReCa, склад Москва, "
                "Меркурий, 620 ₽/кг."
            ),
            "message_datetime": datetime(2026, 12, 8, 9, 2, 0),
            "author_username": "butter_ru",
            "author_display_name": "МолПром",
            "author_bio": None,
            "is_verified_lead": True,
        },
    ]

    stems_resp = _SearchStems(stems=["сливочн", "масл"])
    extract_resp = _TelegramOfferBatch(
        offers=[
            _TelegramOfferItem(
                post_id=302,
                company_name="АвтоОйл",
                is_relevant_supplier=True,
                supplier_type="wholesaler",
                city_or_regions=["Москва", "РФ"],
                product_assortment_summary="Моторное и техническое масло",
                delivery_terms="доставка по РФ",
            ),
            _TelegramOfferItem(
                post_id=303,
                company_name="МолПром",
                is_relevant_supplier=True,
                supplier_type="manufacturer",
                city_or_regions=["Москва"],
                price_info="620 ₽/кг",
                certificates_and_compliance=["Меркурий", "ГОСТ"],
                product_assortment_summary="Масло сливочное 82,5%",
                delivery_terms="склад Москва",
            ),
        ]
    )

    mock_genai = MagicMock()

    async def _fake_generate(*, model: str, contents: str, config: object) -> SimpleNamespace:
        schema = getattr(config, "response_schema", None)
        if schema is _SearchStems:
            return SimpleNamespace(text=stems_resp.model_dump_json())
        if schema is _TelegramOfferBatch:
            # Row 301 ("Парфюмерия") must already be dropped by pre-LLM noise filter
            assert "[POST_ID: 301]" not in contents
            return SimpleNamespace(text=extract_resp.model_dump_json())
        if schema is _OfferRelevanceBatch:
            assert model == "gemini-3.5-flash"
            # Build dynamic verdicts matching exact generated card_ids
            import re as _re

            card_ids = _re.findall(r"\[CARD_ID:\s*([a-f0-9]+)\]", contents)
            verdicts = []
            for cid in card_ids:
                is_butter = f"[CARD_ID: {cid}] Компания: МолПром" in contents
                verdicts.append(
                    _OfferRelevanceCheck(
                        card_id=cid,
                        matches_requested_product=is_butter,
                        is_valid_ru_horeca_offer=is_butter,
                        reason="ok" if is_butter else "моторное масло не является сливочным",
                    )
                )
            return SimpleNamespace(text=_OfferRelevanceBatch(verdicts=verdicts).model_dump_json())
        raise AssertionError(f"Unexpected schema {schema}")

    mock_genai.aio.models.generate_content = AsyncMock(side_effect=_fake_generate)

    connector = SensorTelegramConnector(
        database_url="postgresql://user:pass@localhost:5432/sensor",
        genai_client=mock_genai,
        model="gemini-3.5-flash-lite",
        verify_model="gemini-3.5-flash",
    )
    connector.fetch_candidate_rows = AsyncMock(return_value=rows)  # type: ignore[method-assign]

    cards, scanned, errors = await connector.discover_suppliers(
        search_id="s_butter",
        category="сливочное масло оптом",
        city="Москва",
        requirements=["Меркурий"],
    )
    assert errors == []
    assert scanned == 3
    assert [c.company_name for c in cards] == ["МолПром"]
    assert mock_genai.aio.models.generate_content.call_count == 3
