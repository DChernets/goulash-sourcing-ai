"""Unit tests for Ukraine exclusion, city/region matching, and connector guards."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from backend.connectors.base import RawCandidate
from backend.connectors.maps_discovery import GoogleMapsConnector
from backend.connectors.twogis import TwoGisConnector
from backend.pipeline.orchestrator import SearchOrchestrator
from backend.pipeline.region_filter import (
    clean_city_or_regions,
    has_nationwide_ru_delivery,
    is_sensor_noise_text,
    is_ukrainian_domain,
    is_ukrainian_phone,
    is_ukrainian_supplier,
    is_ukrainian_text,
    text_matches_city,
)


def test_ukraine_detection_and_false_positive_safety() -> None:
    assert is_ukrainian_domain("prom.ua") is True
    assert is_ukrainian_domain("https://shop.kiev.ua/catalog") is True
    assert is_ukrainian_domain("sales@agro.com.ua") is True
    assert is_ukrainian_domain("agro.ru") is False
    assert is_ukrainian_domain("dubai.uae") is False

    assert is_ukrainian_phone("+380 67 123-45-67") is True
    assert is_ukrainian_phone("https://wa.me/380501112233") is True
    assert is_ukrainian_phone("+7 (999) 123-45-67") is False
    assert is_ukrainian_phone("+7 (383) 200-10-20") is False

    assert is_ukrainian_text("Опт сыра в г. Одесса, от 250 грн/кг") is True
    assert is_ukrainian_text("Доставка Нова Пошта по Украине") is True
    assert is_ukrainian_text("ТОВ «Продукт», ЄДРПОУ 12345678") is True
    assert is_ukrainian_text("Доставляємо рибу в Київ та Харків") is True
    assert is_ukrainian_text("Днепр обл Петриковский район 0633350432") is True
    assert is_ukrainian_text("Свіжий завіз яблук, опт") is True

    # Russian false-positive guards (streets, OGRN, surnames, Crimea)
    assert is_ukrainian_text("ООО «Мурманские консервы», ОГРН 1255100000330, РФ") is False
    assert is_ukrainian_text("Москва, Киевское шоссе, 22-й км, офис 5") is False
    assert is_ukrainian_text("Владивосток, ул. Днепровская, 98в") is False
    assert is_ukrainian_text("ИП Львов Сергей Иванович, Москва") is False
    assert is_ukrainian_text("Отгружаем ровно 10 кг в коробке, сумма от 5000 руб") is False
    assert is_ukrainian_text("г. Николаевск-на-Амуре, Хабаровский край") is False
    assert is_ukrainian_text("Севастополь, Крым, доставка СДЭК") is False

    assert is_ukrainian_supplier(city_or_regions=["Львов"]) is True
    assert is_ukrainian_supplier(city_or_regions=["Екатеринбург"]) is False

    assert is_sensor_noise_text("Ищу человека на временную подработку грузчиком") is True
    assert is_sensor_noise_text("Парфюмерия оптом, собственные ароматы") is True
    assert is_sensor_noise_text("Скупаем рыбу оптом в Москве") is True
    assert is_sensor_noise_text("Продаем сливочное масло 82.5% оптом, Москва") is False


def test_city_region_matching_and_nationwide_delivery() -> None:
    assert text_matches_city("Свердловская область, склад Екб", "Екатеринбург") is True
    assert text_matches_city("Доставка по СПб и Ленобласти", "Санкт-Петербург") is True
    assert text_matches_city("По Уфе и Башкортостану", "Уфа") is True
    assert text_matches_city("Читайте условия на сайте", "Чита") is False
    assert text_matches_city("Склад в г. Чита", "Чита") is True

    assert has_nationwide_ru_delivery("Отправка ТК в любые регионы") is True
    assert has_nationwide_ru_delivery("Доставка по РФ") is True
    assert has_nationwide_ru_delivery("Только самовывоз со склада в Самаре") is False

    assert clean_city_or_regions(["Москва", "не указано", "-", "МОСКВА", "РФ"]) == [
        "Москва",
        "РФ",
    ]


@pytest.mark.asyncio
async def test_maps_and_twogis_filter_ukraine_and_preserve_real_city() -> None:
    ua_chunk = SimpleNamespace(
        maps=SimpleNamespace(
            title="КиевРыбаОпт - Google Maps",
            uri="https://maps.google.com/maps?cid=99",
            text=(
                "**Title:** КиевРыбаОпт\n"
                "* **Address:** ул. Крещатик, 10, Киев, Украина\n"
                "* **Phone:** +380 67 000 11 22\n"
                "* **Website:** https://kievfish.com.ua/"
            ),
        )
    )
    resp = SimpleNamespace(
        candidates=[
            SimpleNamespace(grounding_metadata=SimpleNamespace(grounding_chunks=[ua_chunk]))
        ]
    )
    mock_genai = MagicMock()
    mock_genai.aio.models.generate_content = AsyncMock(return_value=resp)

    maps_conn = GoogleMapsConnector(genai_client=mock_genai)
    out = await maps_conn.discover("рыба", "Екатеринбург", [])
    assert out.candidates == []

    # Off-city Maps fallback must not pretend to be local to target_city
    orch = SearchOrchestrator(
        settings=MagicMock(),
        db=MagicMock(),
        genai_client=MagicMock(),
        progress_bus=MagicMock(),
        dadata_enricher=MagicMock(),
    )
    cand = RawCandidate(
        source_type="maps",
        source_label="Карты",
        url="https://maps.google.com/1",
        domain="maps.google.com",
        domain_type="direct_site",
        title="База Юг",
        extra={
            "has_usable_site": False,
            "maps_title": "База Юг",
            "maps_url": "https://maps.google.com/1",
            "address": "г. Краснодар, ул. Складская, 1",
        },
    )
    card = orch._build_card_from_maps_extra("s1", cand, "Екатеринбург", [])
    assert card is not None
    assert card.score_breakdown.region_match == "federal"

    # 2GIS skips Ukrainian items and keeps real non-local address classification
    twogis_payload = {
        "result": {
            "items": [
                {
                    "id": "1_1",
                    "name": "ОдессаОпт",
                    "full_address_name": "Одесса, ул. Дерибасовская, 1",
                    "contact_groups": [
                        {"contacts": [{"type": "website", "value": "https://odessa.ua"}]}
                    ],
                },
                {
                    "id": "2_1",
                    "name": "ТюменьСыр",
                    "address_name": "ул. Республики, 5",
                    "full_address_name": "Тюмень, ул. Республики, 5",
                    "contact_groups": [],
                },
            ]
        }
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=twogis_payload))
    async with httpx.AsyncClient(transport=transport) as http_client:
        twogis = TwoGisConnector(api_key="test-key")
        cards, scanned, errors = await twogis.discover_suppliers(
            http_client=http_client,
            search_id="s1",
            category="сыр",
            city="Екатеринбург",
            requirements=[],
        )
    assert errors == []
    assert scanned == 2
    assert len(cards) == 1
    assert cards[0].company_name == "ТюменьСыр"
    assert cards[0].score_breakdown.region_match == "federal"
