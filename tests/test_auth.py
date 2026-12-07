"""Authentication, tenant isolation, legacy migration, and admin RBAC tests."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
import httpx
import pytest

from backend.auth import (
    LoginThrottle,
    hash_password,
    normalize_username,
    validate_password,
    verify_password,
)
from backend.config import Settings
from backend.main import create_app
from backend.pipeline.scorer import score_supplier
from backend.schemas import SupplierCard


def test_auth_primitives_scrypt_and_throttle() -> None:
    assert normalize_username(" Anna.HR_01 ") == "anna.hr_01"
    with pytest.raises(ValueError):
        normalize_username("bad user!")

    assert validate_password("secret123") == "secret123"
    with pytest.raises(ValueError):
        validate_password("short")

    hashed = hash_password("MyStrongPass1!")
    assert hashed.startswith("scrypt$")
    assert verify_password("MyStrongPass1!", hashed) is True
    assert verify_password("wrong", hashed) is False

    throttle = LoginThrottle(max_failures=2, window_sec=60)
    assert throttle.is_blocked("ip:1.1.1.1") is False
    throttle.register_failure("ip:1.1.1.1", "user:test")
    assert throttle.is_blocked("ip:1.1.1.1") is False
    throttle.register_failure("ip:1.1.1.1", "user:test")
    assert throttle.is_blocked("ip:1.1.1.1", "user:test") is True
    throttle.reset("ip:1.1.1.1", "user:test")
    assert throttle.is_blocked("ip:1.1.1.1") is False


@pytest.mark.asyncio
async def test_multi_tenant_isolation_and_csrf(tmp_path: Path) -> None:
    db_file = tmp_path / "tenant_isolation.db"
    cfg = Settings(
        database_path=str(db_file),
        gemini_api_key="test-key",
        dadata_api_key="",
        frontend_dist_dir=str(tmp_path / "missing_dist"),
    )
    app = create_app(settings=cfg)
    await app.state.db.init_db()
    transport = httpx.ASGITransport(app=app)

    async with (
        httpx.AsyncClient(transport=transport, base_url="http://test") as anon,
        httpx.AsyncClient(transport=transport, base_url="http://test") as client_a,
        httpx.AsyncClient(transport=transport, base_url="http://test") as client_b,
    ):
        r_me = await anon.get("/api/auth/me")
        assert r_me.status_code == 200
        assert r_me.json()["authenticated"] is False

        assert (await anon.get("/api/searches")).status_code == 401

        r_csrf = await anon.post("/api/auth/demo", headers={"Origin": "https://evil.example"})
        assert r_csrf.status_code == 403

        r_reg_a = await client_a.post(
            "/api/auth/register",
            json={"username": "buyer_a", "display_name": "Buyer A", "password": "password123"},
        )
        assert r_reg_a.status_code == 201
        user_a_id = r_reg_a.json()["user"]["id"]

        r_reg_b = await client_b.post(
            "/api/auth/register",
            json={"username": "buyer_b", "password": "password456"},
        )
        assert r_reg_b.status_code == 201

        sid_a = await app.state.db.create_search(
            category="говядина оптом",
            city="Москва",
            requirements=["Меркурий"],
            sources=["web"],
            user_id=user_a_id,
        )
        bd = score_supplier(
            "wholesaler", "Москва", ["Москва"], [], [], [], None, None, None, [], None
        )
        await app.state.db.save_supplier(
            SupplierCard(
                id="sup_a1",
                search_id=sid_a,
                source_type="web",
                source_label="Web",
                source_url="https://meat-a.ru",
                domain="meat-a.ru",
                company_name="Мясо А",
                supplier_type="wholesaler",
                score=bd.total,
                score_breakdown=bd,
                scraped_at=datetime.now(UTC),
            )
        )

        # User A sees own search, User B is completely isolated
        assert len((await client_a.get("/api/searches")).json()) == 1
        assert (await client_b.get("/api/searches")).json() == []
        assert (await client_b.get(f"/api/searches/{sid_a}")).status_code == 404
        assert (await client_b.get(f"/api/searches/{sid_a}/export.csv")).status_code == 404
        assert (await client_b.get(f"/api/searches/{sid_a}/stream")).status_code == 404
        assert (await client_b.post(f"/api/searches/{sid_a}/refresh")).status_code == 404
        assert (await client_b.get("/api/suppliers/sup_a1")).status_code == 404
        assert (
            await client_b.patch("/api/suppliers/sup_a1", json={"status": "shortlist"})
        ).status_code == 404
        assert (
            await client_b.post("/api/suppliers/sup_a1/rfq", json={"channel": "email"})
        ).status_code == 404
        assert (
            await client_b.post("/api/compare", json={"supplier_ids": ["sup_a1", "sup_a2"]})
        ).status_code == 404


@pytest.mark.asyncio
async def test_legacy_db_migrates_to_demo_and_admin_controls(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy_goulash.db"
    async with aiosqlite.connect(str(db_file)) as conn:
        await conn.executescript(
            """
            CREATE TABLE searches (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                city TEXT NOT NULL,
                requirements_json TEXT NOT NULL,
                sources_json TEXT NOT NULL,
                status TEXT NOT NULL,
                error_message TEXT,
                stats_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                completed_at TEXT,
                is_preset INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO searches (
                id, category, city, requirements_json, sources_json,
                status, created_at, is_preset
            ) VALUES (
                'legacy1', 'моцарелла', 'Москва', '[]', '["web"]',
                'completed', '2026-12-01T10:00:00+00:00', 1
            );
            """
        )
        await conn.commit()

    cfg = Settings(
        database_path=str(db_file),
        gemini_api_key="test-key",
        dadata_api_key="",
        admin_username="boss",
        admin_password="AdminStrongPassword1",
        frontend_dist_dir=str(tmp_path / "missing_dist"),
    )
    app = create_app(settings=cfg)
    await app.state.db.init_db()
    await app.state.db.ensure_demo_user(cfg.demo_username)
    await app.state.db.ensure_admin_user(
        cfg.admin_username, "Админ", hash_password(cfg.admin_password)
    )
    transport = httpx.ASGITransport(app=app)

    async with (
        httpx.AsyncClient(transport=transport, base_url="http://test") as demo_client,
        httpx.AsyncClient(transport=transport, base_url="http://test") as admin_client,
        httpx.AsyncClient(transport=transport, base_url="http://test") as user_client,
    ):
        assert (await demo_client.post("/api/auth/demo")).status_code == 200
        demo_searches = (await demo_client.get("/api/searches")).json()
        assert [s["id"] for s in demo_searches] == ["legacy1"]
        assert (await demo_client.get("/api/admin/users")).status_code == 403

        r_admin_login = await admin_client.post(
            "/api/auth/login",
            json={"username": "boss", "password": "AdminStrongPassword1"},
        )
        assert r_admin_login.status_code == 200
        assert r_admin_login.json()["user"]["is_admin"] is True

        r_create = await admin_client.post(
            "/api/admin/users",
            json={"username": "hr_olga", "display_name": "HR Ольга", "password": "hrpassword1"},
        )
        assert r_create.status_code == 201
        olga_id = r_create.json()["user"]["id"]

        assert (
            await user_client.post(
                "/api/auth/login", json={"username": "hr_olga", "password": "hrpassword1"}
            )
        ).status_code == 200
        assert (await user_client.get("/api/searches")).json() == []

        # Deactivating user invalidates active session immediately
        assert (
            await admin_client.post(
                f"/api/admin/users/{olga_id}/active", json={"is_active": False}
            )
        ).status_code == 200
        assert (await user_client.get("/api/searches")).status_code == 401
        assert (
            await user_client.post(
                "/api/auth/login", json={"username": "hr_olga", "password": "hrpassword1"}
            )
        ).status_code == 401
