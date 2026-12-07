"""Unit tests for Google Maps, B2B directory, 2GIS connectors, and pre-crawl dedupe."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from backend.connectors.base import RawCandidate
from backend.connectors.maps_discovery import GoogleMapsConnector, is_retail_chain, parse_maps_chunk
from backend.connectors.twogis import TwoGisConnector
from backend.pipeline.orchestrator import SearchOrchestrator


def test_parse_maps_chunk_and_retail_filter() -> None:
    chunk = SimpleNamespace(
        maps=SimpleNamespace(
            title="Dalimo - Google Maps",
            uri="https://maps.google.com/maps?cid=123",
            text=(
                "**Title:** Dalimo\n\n"
                "* **Address:** Zavodskoye Shosse, 20, Samara\n"
                "* **Rating:** 4.6 (210 reviews)\n"
                "* **Phone:** +7 800 500-40-90\n"
                "* **Website:** http://www.dalimo.com/\n"
                "* **Description:** Оптовый дистрибьютор продуктов"
            ),
        )
    )
    parsed = parse_maps_chunk(chunk)
    assert parsed is not None
    assert parsed.title == "Dalimo"
    assert parsed.rating == 4.6
    assert parsed.reviews_count == 210
    assert parsed.phone == "+7 800 500-40-90"
    assert parsed.website == "http://www.dalimo.com/"
    assert is_retail_chain("Пятёрочка", "Супермаркет") is True
    assert is_retail_chain("Dalimo", "Оптовый дистрибьютор") is False


@pytest.mark.asyncio
async def test_google_maps_connector_filters_retail_and_keeps_local_no_website() -> None:
    retail_chunk = SimpleNamespace(
        maps=SimpleNamespace(
            title="Пятёрочка - Google Maps",
            uri="https://maps.google.com/maps?cid=1",
            text="**Title:** Пятёрочка\n* **Rating:** 4.1 (50 reviews)",
        )
    )
    depot_chunk = SimpleNamespace(
        maps=SimpleNamespace(
            title="Агропарк Опт - Google Maps",
            uri="https://maps.google.com/maps?cid=2",
            text=(
                "**Title:** Агропарк Опт\n"
                "* **Address:** ул. Складская, 5, Самара\n"
                "* **Rating:** 4.7 (42 reviews)\n"
                "* **Phone:** +7 846 321-04-97"
            ),
        )
    )
    resp = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(
                    grounding_chunks=[retail_chunk, depot_chunk]
                )
            )
        ]
    )
    mock_genai = MagicMock()
    mock_genai.aio.models.generate_content = AsyncMock(return_value=resp)

    conn = GoogleMapsConnector(genai_client=mock_genai)
    out = await conn.discover("сыр оптом", "Самара", [])
    assert len(out.candidates) == 1
    c = out.candidates[0]
    assert c.source_type == "maps"
    assert c.title == "Агропарк Опт"
    assert c.extra["has_usable_site"] is False
    assert c.extra["rating"] == 4.7


@pytest.mark.asyncio
async def test_twogis_connector_parses_items_and_respects_disabled() -> None:
    disabled = TwoGisConnector(api_key="")
    assert disabled.enabled is False

    payload = {
        "result": {
            "items": [
                {
                    "id": "70000001000000001_123",
                    "name": "ПродПоставка Опт",
                    "address_name": "ул. Промышленная, 12",
                    "full_address_name": "Самара, ул. Промышленная, 12",
                    "reviews": {"general_rating": 4.8, "general_review_count": 19},
                    "rubrics": [{"name": "Оптовая продажа продуктов"}],
                    "contact_groups": [
                        {
                            "contacts": [
                                {"type": "phone", "value": "+78462001020"},
                                {"type": "website", "value": "https://prodpost.ru"},
                                {"type": "telegram", "value": "https://t.me/prodpost"},
                            ]
                        }
                    ],
                }
            ]
        }
    }

    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
    async with httpx.AsyncClient(transport=transport) as http_client:
        conn = TwoGisConnector(api_key="demo-key")
        cards, scanned, errors = await conn.discover_suppliers(
            http_client=http_client,
            search_id="s1",
            category="сыр",
            city="Самара",
            requirements=[],
        )

    assert errors == []
    assert scanned == 1
    assert len(cards) == 1
    assert cards[0].source_type == "twogis"
    assert cards[0].rating == 4.8
    assert cards[0].phones == ["+7 (846) 200-10-20"]
    assert cards[0].messengers == ["https://t.me/prodpost"]


def test_merge_candidates_before_crawl_merges_maps_extra() -> None:
    web = [
        RawCandidate(
            source_type="web",
            source_label="Web",
            url="https://dalimo.com/",
            domain="dalimo.com",
            domain_type="direct_site",
            title="Dalimo",
        )
    ]
    maps = [
        RawCandidate(
            source_type="maps",
            source_label="Карты · Google Maps",
            url="http://www.dalimo.com/",
            domain="dalimo.com",
            domain_type="direct_site",
            title="Dalimo",
            extra={"has_usable_site": True, "rating": 4.6, "address": "Samara"},
        )
    ]
    merged = SearchOrchestrator._merge_candidates_before_crawl(web, maps)
    assert len(merged) == 1
    assert merged[0].extra["rating"] == 4.6
    assert "Карты" in merged[0].source_label
