"""Unit and API tests for Gemini retries/503 handling, DaData cities, and grounded reviews."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from google.genai import errors as genai_errors

from backend.config import Settings
from backend.enrichment.dadata import DaDataEnricher
from backend.main import create_app
from backend.pipeline.decision import DecisionServiceUnavailableError, call_genai_with_retry
from backend.pipeline.reviews import fetch_supplier_reputation, unwrap_review_url
from backend.pipeline.scorer import score_supplier
from backend.pipeline.validators import localize_ru_address
from backend.schemas import ReviewSource, SupplierCard, SupplierReputation


@pytest.mark.asyncio
async def test_call_genai_retry_and_503_exhaustion() -> None:
    err_503 = genai_errors.ServerError(
        503,
        {"error": {"code": 503, "message": "High demand", "status": "UNAVAILABLE"}},
        None,
    )
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        side_effect=[err_503, SimpleNamespace(text='{"ok": true}')]
    )

    with patch("backend.pipeline.decision.asyncio.sleep", new=AsyncMock()):
        resp = await call_genai_with_retry(
            mock_client,
            model="gemini-3.5-flash",
            contents="hello",
            config=MagicMock(),
            max_attempts=3,
        )
    assert resp.text == '{"ok": true}'
    assert mock_client.aio.models.generate_content.call_count == 2

    mock_fail = MagicMock()
    mock_fail.aio.models.generate_content = AsyncMock(side_effect=[err_503, err_503, err_503])
    with (
        patch("backend.pipeline.decision.asyncio.sleep", new=AsyncMock()),
        pytest.raises(DecisionServiceUnavailableError),
    ):
        await call_genai_with_retry(
            mock_fail,
            model="gemini-3.5-flash",
            contents="hello",
            config=MagicMock(),
            max_attempts=3,
        )


def test_scorer_handles_positive_and_negative_reputation() -> None:
    base = score_supplier(
        "wholesaler", "Москва", ["Москва"], [], [], [], None, None, None, [], None
    )
    pos = score_supplier(
        "wholesaler",
        "Москва",
        ["Москва"],
        [],
        [],
        [],
        None,
        None,
        None,
        [],
        None,
        reputation=SupplierReputation(
            sentiment="positive",
            rating_estimate=4.8,
            summary="Отзывы хорошие",
            sources=[ReviewSource(title="Яндекс Карты", url="https://yandex.ru/maps/org/1")],
            checked_at=datetime.now(UTC),
        ),
    )
    neg = score_supplier(
        "wholesaler",
        "Москва",
        ["Москва"],
        [],
        [],
        [],
        None,
        None,
        None,
        [],
        None,
        reputation=SupplierReputation(
            sentiment="negative",
            rating_estimate=2.1,
            summary="Жалобы на срыв сроков",
            cons=["срыв сроков доставки"],
            sources=[ReviewSource(title="Отзовик", url="https://otzovik.com/review_1.html")],
            checked_at=datetime.now(UTC),
        ),
    )
    assert pos.total == base.total + 3
    assert any("положительные отзывы" in c.reason for c in pos.components)
    assert neg.total == max(0, base.total - 8)
    assert any("Негативные отзывы" in f for f in neg.risk_flags)


@pytest.mark.asyncio
async def test_fetch_supplier_reputation_grounded_and_not_found() -> None:
    bd = score_supplier("wholesaler", "Москва", ["Москва"], [], [], [], None, None, None, [], None)
    card = SupplierCard(
        id="s1",
        search_id="search1",
        source_type="web",
        source_label="Web",
        source_url="https://gfc-russia.ru",
        domain="gfc-russia.ru",
        company_name="GFC",
        supplier_type="wholesaler",
        score=bd.total,
        score_breakdown=bd,
        scraped_at=datetime.now(UTC),
    )

    grounded_resp = SimpleNamespace(
        text=(
            '{"sentiment": "positive", "rating_estimate": 4.7, '
            '"summary": "Стабильные поставки HoReCa.", "pros": ["быстрая отгрузка"], "cons": [], '
            '"snippets": [{"platform": "Отзовик", "author": "Иван П.", "date": "2026", '
            '"rating": 5, "quote": "Привезли охлаждённый лосось за 4 часа, накладные в ЭДО."}]}'
        ),
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(
                    grounding_chunks=[
                        SimpleNamespace(
                            web=SimpleNamespace(uri="https://otzovik.com/gfc", title="Отзовик")
                        ),
                        SimpleNamespace(
                            web=SimpleNamespace(uri="https://gfc-russia.ru/about", title="GFC")
                        ),
                    ]
                )
            )
        ],
    )
    mock_genai = MagicMock()
    mock_genai.aio.models.generate_content = AsyncMock(return_value=grounded_resp)

    transport = httpx.MockTransport(lambda req: httpx.Response(200, text="ok"))
    async with httpx.AsyncClient(transport=transport) as http_client:
        rep = await fetch_supplier_reputation(
            mock_genai,
            http_client,
            model="gemini-3.5-flash-lite",
            supplier=card,
            city="Москва",
        )
    assert rep.sentiment == "positive"
    assert rep.rating_estimate == 4.7
    assert [s.url for s in rep.sources] == ["https://otzovik.com/gfc"]
    assert len(rep.snippets) == 1
    assert rep.snippets[0].url == "https://otzovik.com/gfc"
    assert "лосось" in rep.snippets[0].quote

    # Without external grounding chunks -> strictly not_found
    empty_resp = SimpleNamespace(
        text='{"sentiment": "positive", "summary": "Выдуманный отзыв"}',
        candidates=[SimpleNamespace(grounding_metadata=SimpleNamespace(grounding_chunks=[]))],
    )
    mock_genai.aio.models.generate_content = AsyncMock(return_value=empty_resp)
    async with httpx.AsyncClient(transport=transport) as http_client:
        rep_empty = await fetch_supplier_reputation(
            mock_genai,
            http_client,
            model="gemini-3.5-flash-lite",
            supplier=card,
            city="Москва",
        )
    assert rep_empty.sentiment == "not_found"


def test_localize_ru_address_and_unwrap_review_url() -> None:
    import re

    loc = localize_ru_address(
        "Chusovskoy Trakt, 5, Yekaterinburg, Sverdlovsk Oblast, Russia, 620043"
    )
    assert loc is not None
    assert "Чусовской тракт" in loc
    assert "Екатеринбург" in loc
    assert "Свердловская обл." in loc
    assert not re.search(r"[A-Za-z]", loc)

    loc2 = localize_ru_address("Otkrytoye Shosse, 13c1, Moscow, Russia, 107143")
    assert loc2 == "Открытое шоссе, 13с1, Москва, Россия, 107143"

    raw_2gis = (
        "https://2gis.ru/museum?return_url="
        "https%3A%2F%2F2gis.ru%2Fekaterinburg%2Ffirm%2F70000001082411999%2Ftab%2Freviews"
    )
    assert unwrap_review_url(raw_2gis) == (
        "https://2gis.ru/ekaterinburg/firm/70000001082411999/tab/reviews"
    )


@pytest.mark.asyncio
async def test_city_suggest_and_reviews_and_503_endpoints(tmp_path: Path) -> None:
    dadata_payload = {
        "suggestions": [
            {
                "value": "г Екатеринбург",
                "data": {"city": "Екатеринбург", "region_with_type": "Свердловская обл"},
            },
            {
                "value": "г Екатеринбург",
                "data": {"city": "Екатеринбург", "region_with_type": "Свердловская обл"},
            },
            {
                "value": "с Екатериновка",
                "data": {"settlement": "Екатериновка", "region_with_type": "Саратовская обл"},
            },
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=dadata_payload))
    async with httpx.AsyncClient(transport=transport) as http_client:
        enricher = DaDataEnricher(api_key="test-dadata")
        cities = await enricher.suggest_cities(http_client, "екат")
    assert cities == [
        {"city": "Екатеринбург", "region": "Свердловская обл"},
        {"city": "Екатериновка", "region": "Саратовская обл"},
    ]

    db_file = tmp_path / "reviews_api.db"
    cfg = Settings(
        database_path=str(db_file),
        gemini_api_key="test-key",
        dadata_api_key="test-dadata",
        frontend_dist_dir=str(tmp_path / "missing_dist"),
    )
    app = create_app(settings=cfg)
    await app.state.db.init_db()
    demo = await app.state.db.ensure_demo_user()
    sid = await app.state.db.create_search(
        category="кофе оптом",
        city="Москва",
        requirements=[],
        sources=["web"],
        user_id=demo["id"],
    )
    bd = score_supplier("wholesaler", "Москва", ["Москва"], [], [], [], None, None, None, [], None)
    await app.state.db.save_supplier(
        SupplierCard(
            id="sup_rev",
            search_id=sid,
            source_type="web",
            source_label="Web",
            source_url="https://coffee.ru",
            domain="coffee.ru",
            company_name="КофеПро",
            supplier_type="wholesaler",
            city_or_regions=["Москва"],
            score=bd.total,
            score_breakdown=bd,
            scraped_at=datetime.now(UTC),
        )
    )

    asgi_transport = httpx.ASGITransport(app=app)
    async with (
        httpx.AsyncClient(transport=asgi_transport, base_url="http://test") as client,
        httpx.AsyncClient(transport=asgi_transport, base_url="http://test") as other_user,
    ):
        assert (await client.post("/api/auth/demo")).status_code == 200
        assert (
            await other_user.post(
                "/api/auth/register", json={"username": "stranger", "password": "password123"}
            )
        ).status_code == 201

        with patch.object(
            app.state.dadata_enricher,
            "suggest_cities",
            new=AsyncMock(return_value=[{"city": "Екатеринбург", "region": "Свердловская обл"}]),
        ):
            r_city = await client.get("/api/cities/suggest", params={"q": "екат"})
            assert r_city.status_code == 200
            assert r_city.json()["cities"][0]["city"] == "Екатеринбург"

        # Tenant isolation on /reviews
        assert (await other_user.post("/api/suppliers/sup_rev/reviews")).status_code == 404

        # Simulated 503 overload -> returns clean 503 JSON, never raw 500
        err_503 = DecisionServiceUnavailableError("ИИ-сервис временно перегружен (503).")
        with patch("backend.api.routes.generate_rfq", new=AsyncMock(side_effect=err_503)):
            r_rfq_503 = await client.post("/api/suppliers/sup_rev/rfq", json={"channel": "email"})
            assert r_rfq_503.status_code == 503
            assert "перегружен" in r_rfq_503.json()["detail"]

        mock_rep = SupplierReputation(
            sentiment="positive",
            rating_estimate=4.9,
            summary="Отличный обжарщик",
            pros=["свежая обжарка"],
            cons=[],
            sources=[ReviewSource(title="2ГИС", url="https://2gis.ru/firm/1")],
            checked_at=datetime.now(UTC),
        )
        with patch(
            "backend.pipeline.orchestrator.fetch_supplier_reputation",
            new=AsyncMock(return_value=mock_rep),
        ):
            r_rev = await client.post("/api/suppliers/sup_rev/reviews")
            assert r_rev.status_code == 200
            assert r_rev.json()["reputation"]["sentiment"] == "positive"
            assert r_rev.json()["score"] == bd.total + 3
