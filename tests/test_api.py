"""API and SQLite repository tests using an isolated temporary database."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from backend.config import Settings
from backend.main import create_app
from backend.pipeline.scorer import score_supplier
from backend.schemas import CompareResponse, RfqResponse, SupplierCard, SupplierCompareNote


async def _seed_sample_search(app, user_id: str) -> tuple[str, list[str]]:
    db = app.state.db
    sid = await db.create_search(
        category="сыр моцарелла оптом",
        city="Екатеринбург",
        requirements=["Меркурий"],
        sources=["web"],
        user_id=user_id,
    )
    await db.update_search_status(sid, "completed", stats={"relevant_saved": 2})

    bd1 = score_supplier(
        "manufacturer",
        "Екатеринбург",
        ["Екатеринбург"],
        ["+7 (343) 200-00-01"],
        ["sales@cheese1.ru"],
        [],
        "Доставка по Екатеринбургу",
        "от 20 кг",
        "490 ₽/кг",
        ["Меркурий"],
        None,
    )
    bd2 = score_supplier(
        "wholesaler",
        "Екатеринбург",
        ["Екатеринбург"],
        ["+7 (343) 200-00-02"],
        [],
        [],
        None,
        None,
        None,
        [],
        None,
    )
    now = datetime.now(UTC)
    c1 = SupplierCard(
        id="sup1",
        search_id=sid,
        source_type="web",
        source_label="Web",
        source_url="https://cheese1.ru",
        domain="cheese1.ru",
        company_name="УралСыр",
        supplier_type="manufacturer",
        city_or_regions=["Екатеринбург"],
        phones=["+7 (343) 200-00-01"],
        emails=["sales@cheese1.ru"],
        delivery_terms="Доставка по Екатеринбургу",
        min_order="от 20 кг",
        price_info="490 ₽/кг",
        certificates_and_compliance=["Меркурий"],
        score=bd1.total,
        score_breakdown=bd1,
        scraped_at=now,
    )
    c2 = SupplierCard(
        id="sup2",
        search_id=sid,
        source_type="web",
        source_label="Web",
        source_url="https://cheese2.ru",
        domain="cheese2.ru",
        company_name="СырОпт",
        supplier_type="wholesaler",
        city_or_regions=["Екатеринбург"],
        phones=["+7 (343) 200-00-02"],
        score=bd2.total,
        score_breakdown=bd2,
        scraped_at=now,
    )
    await db.save_supplier(c1)
    await db.save_supplier(c2)
    return sid, ["sup1", "sup2"]


@pytest.mark.asyncio
async def test_spa_blocks_path_traversal(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET", encoding="utf-8")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>ok</html>", encoding="utf-8")
    cfg = Settings(
        database_path=str(tmp_path / "db.sqlite"),
        gemini_api_key="test-key",
        frontend_dist_dir=str(dist),
    )
    app = create_app(settings=cfg)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for encoded in ("..%2f..%2fsecret.txt", "..%2Fsecret.txt", "%2e%2e%2fsecret.txt"):
            r = await client.get(f"/{encoded}")
            assert "TOP SECRET" not in r.text, f"Traversal leaked for {encoded}"
        r_index = await client.get("/any/spa/route")
        assert r_index.status_code == 200
        assert "ok" in r_index.text


@pytest.mark.asyncio
async def test_api_lifecycle_and_exports(tmp_path: Path) -> None:
    db_file = tmp_path / "test_goulash.db"
    cfg = Settings(
        database_path=str(db_file),
        gemini_api_key="test-key",
        dadata_api_key="",
        frontend_dist_dir=str(tmp_path / "missing_dist"),
    )
    app = create_app(settings=cfg)
    await app.state.db.init_db()
    demo_user = await app.state.db.ensure_demo_user()

    sid, sup_ids = await _seed_sample_search(app, demo_user["id"])

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r_demo = await client.post("/api/auth/demo")
        assert r_demo.status_code == 200

        r_health = await client.get("/healthz")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"
        assert r_health.json()["version"] == "1.0.0"
        assert r_health.json()["maps_configured"] is True
        assert r_health.json()["sensor_configured"] is False
        assert r_health.json()["twogis_configured"] is False

        r_openapi = await client.get("/openapi.json")
        assert r_openapi.status_code == 200
        openapi = r_openapi.json()
        assert openapi["info"]["version"] == "1.0.0"
        assert openapi["paths"]["/api/auth/login"]["post"]["tags"] == ["Auth"]
        assert "LoginRequest" in openapi["components"]["schemas"]

        r_list = await client.get("/api/searches")
        assert r_list.status_code == 200
        assert len(r_list.json()) == 1
        assert r_list.json()[0]["suppliers_count"] == 2

        r_detail = await client.get(f"/api/searches/{sid}")
        assert r_detail.status_code == 200
        assert r_detail.json()["suppliers"][0]["id"] == "sup1"

        r_patch = await client.patch(
            "/api/suppliers/sup2",
            json={"status": "shortlist", "notes": "Позвонить завтра"},
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["status"] == "shortlist"
        assert r_patch.json()["notes"] == "Позвонить завтра"

        r_csv = await client.get(f"/api/searches/{sid}/export.csv")
        assert r_csv.status_code == 200
        text_csv = r_csv.content.decode("utf-8-sig")
        assert "УралСыр" in text_csv
        assert "Позвонить завтра" in text_csv

        r_stream = await client.get(f"/api/searches/{sid}/stream")
        assert r_stream.status_code == 200
        assert "event: complete" in r_stream.text

        # Validation error: < 2 suppliers
        r_bad_cmp = await client.post("/api/compare", json={"supplier_ids": ["sup1"]})
        assert r_bad_cmp.status_code == 422

        fake_cmp = CompareResponse(
            id="cmp1",
            search_id=sid,
            supplier_ids=sup_ids,
            recommended_supplier_id="sup1",
            recommendation_headline="Начать с УралСыр",
            recommendation_reasoning="Есть цена, MOQ и Меркурий.",
            per_supplier_notes=[
                SupplierCompareNote(
                    supplier_id="sup1",
                    company_name="УралСыр",
                    strengths=["Цена и Меркурий"],
                    gaps=[],
                    best_for="Быстрый старт",
                )
            ],
            checklist_before_order=["Запросить сертификаты"],
            created_at=datetime.now(UTC),
        )
        with patch("backend.api.routes.compare_suppliers", new=AsyncMock(return_value=fake_cmp)):
            r_cmp = await client.post("/api/compare", json={"supplier_ids": sup_ids})
            assert r_cmp.status_code == 200
            assert r_cmp.json()["recommended_supplier_id"] == "sup1"

        fake_rfq = RfqResponse(
            supplier_id="sup2",
            channel="telegram",
            subject=None,
            message="Добрый день! Подскажите прайс и MOQ по моцарелле.",
            missing_fields=["актуальный прайс-лист с ценами для HoReCa"],
        )
        with patch("backend.api.routes.generate_rfq", new=AsyncMock(return_value=fake_rfq)):
            r_rfq = await client.post("/api/suppliers/sup2/rfq", json={"channel": "telegram"})
            assert r_rfq.status_code == 200
            assert "прайс" in r_rfq.json()["message"]


@pytest.mark.asyncio
async def test_hydration_backfills_region_tiering_for_legacy_cards(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy.db"
    cfg = Settings(database_path=str(db_file), gemini_api_key="test-key")
    app = create_app(settings=cfg)
    await app.state.db.init_db()
    demo = await app.state.db.ensure_demo_user()
    db = app.state.db

    sid = await db.create_search("ягоды", "Владивосток", [], ["web"], user_id=demo["id"])
    bd = score_supplier(
        "manufacturer",
        "Владивосток",
        ["Севастополь", "Крым"],
        ["+7 978 609-65-29"],
        [],
        [],
        "Севастополь, доставка СДЭК",
        None,
        None,
        [],
        None,
    )
    card = SupplierCard(
        id="leg1",
        search_id=sid,
        source_type="web",
        source_label="Web",
        source_url="https://x.ru",
        domain="x.ru",
        company_name="КрымЯгода",
        supplier_type="manufacturer",
        city_or_regions=["Севастополь", "Крым"],
        phones=["+7 978 609-65-29"],
        delivery_terms="Севастополь, доставка СДЭК",
        score=bd.total,
        score_breakdown=bd,
        scraped_at=datetime.now(UTC),
    )
    legacy_payload = json.loads(card.model_dump_json())
    assert '"region_match":' in json.dumps(legacy_payload)
    del legacy_payload["score_breakdown"]["region_match"]
    now_iso = card.scraped_at.isoformat()
    async with db._connect() as conn:
        await conn.execute(
            "INSERT INTO suppliers (id, search_id, source_type, domain, source_url, company_name,"
            " inn, score, status, notes, card_json, scraped_at, updated_at)"
            " VALUES (?,?,?,?,?,?,NULL,?, 'new', '', ?, ?, ?)",
            (
                "leg1",
                sid,
                "web",
                "x.ru",
                "https://x.ru",
                "КрымЯгода",
                bd.total,
                json.dumps(legacy_payload, ensure_ascii=False),
                now_iso,
                now_iso,
            ),
        )
        await conn.commit()

    detail = await db.get_search(sid, user_id=demo["id"])
    hydrated = detail.suppliers[0]
    assert hydrated.score_breakdown.region_match == "federal"
    assert any("Владивосток не подтверждена" in f for f in hydrated.score_breakdown.risk_flags)

    fresh = card.model_copy(update={"id": "fresh1"})
    await db.save_supplier(fresh)
    reread = await db.get_search(sid, user_id=demo["id"])
    fresh_card = next(s for s in reread.suppliers if s.id == "fresh1")
    assert fresh_card.score_breakdown.region_match == bd.region_match
