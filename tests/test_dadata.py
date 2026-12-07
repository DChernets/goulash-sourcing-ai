"""Unit tests for DaData EGRUL/EGRIP lookup and legal-name disambiguation."""

from __future__ import annotations

import json

import httpx
import pytest

from backend.enrichment.dadata import (
    DaDataEnricher,
    normalize_legal_core,
    select_unambiguous_suggest,
)


def test_normalize_legal_core() -> None:
    assert normalize_legal_core('ООО «Атлант Фиш»') == "атлант фиш"
    assert normalize_legal_core('Общество с ограниченной ответственностью "ПАКСТАР МАРКЕТ"') == (
        "пакстар маркет"
    )
    assert normalize_legal_core("ИП Иванов Иван Иванович") == "иванов иван иванович"


def test_select_unambiguous_suggest_city_tiebreak() -> None:
    suggestions = [
        {
            "value": 'ООО "ВЕКТОР"',
            "data": {
                "inn": "7701000001",
                "name": {"short_with_opf": 'ООО "ВЕКТОР"'},
                "address": {"value": "г Москва, ул Ленина, д 1"},
            },
        },
        {
            "value": 'ООО "ВЕКТОР"',
            "data": {
                "inn": "6601000002",
                "name": {"short_with_opf": 'ООО "ВЕКТОР"'},
                "address": {"value": "г Екатеринбург, ул Мира, д 5"},
            },
        },
    ]
    assert select_unambiguous_suggest(suggestions, "ООО «Вектор»", city=None) is None
    chosen = select_unambiguous_suggest(suggestions, "ООО «Вектор»", city="Екатеринбург")
    assert chosen is not None
    assert chosen["data"]["inn"] == "6601000002"


@pytest.mark.asyncio
async def test_dadata_enricher_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if "findById" in str(request.url):
            assert body["query"] == "7707449675"
            return httpx.Response(
                200,
                json={
                    "suggestions": [
                        {
                            "value": 'ООО "ПАКСТАР МАРКЕТ"',
                            "data": {
                                "inn": "7707449675",
                                "ogrn": "1217700123456",
                                "kpp": "770701001",
                                "okved": "46.90",
                                "name": {
                                    "short_with_opf": 'ООО "ПАКСТАР МАРКЕТ"',
                                    "full_with_opf": (
                                        'ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ "ПАКСТАР МАРКЕТ"'
                                    ),
                                },
                                "state": {
                                    "status": "ACTIVE",
                                    "registration_date": 1612137600000,
                                },
                                "address": {"value": "г Москва"},
                            },
                        }
                    ]
                },
            )
        return httpx.Response(200, json={"suggestions": []})

    enricher = DaDataEnricher(api_key="test-token")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        profile = await enricher.enrich(client, inn="7707449675", legal_name=None, city="Москва")
        assert profile is not None
        assert profile.inn == "7707449675"
        assert profile.status == "ACTIVE"
        assert profile.match_method == "inn_exact"
        assert profile.age_years is not None and profile.age_years > 0

    disabled = DaDataEnricher(api_key="")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await disabled.enrich(client, inn="7707449675", legal_name=None) is None
