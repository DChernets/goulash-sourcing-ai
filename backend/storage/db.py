"""Async SQLite repository (WAL mode) for searches, suppliers, and comparisons."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiosqlite

from backend.pipeline.reviews import human_review_source_title, unwrap_review_url
from backend.pipeline.scorer import apply_region_tiering
from backend.pipeline.validators import localize_ru_address
from backend.schemas import (
    CompareResponse,
    SearchDetailResponse,
    SearchStatus,
    SearchSummaryResponse,
    SourceType,
    SupplierCard,
    SupplierStatus,
)

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    is_admin INTEGER NOT NULL DEFAULT 0,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sessions_user
    ON sessions(user_id);

CREATE TABLE IF NOT EXISTS searches (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL DEFAULT '',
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

CREATE TABLE IF NOT EXISTS suppliers (
    id TEXT PRIMARY KEY,
    search_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    domain TEXT NOT NULL,
    source_url TEXT NOT NULL,
    company_name TEXT NOT NULL,
    inn TEXT,
    score INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'new',
    notes TEXT NOT NULL DEFAULT '',
    card_json TEXT NOT NULL,
    scraped_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (search_id) REFERENCES searches(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_suppliers_search_score
    ON suppliers(search_id, score DESC);

CREATE TABLE IF NOT EXISTS comparisons (
    id TEXT PRIMARY KEY,
    search_id TEXT NOT NULL,
    supplier_ids_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (search_id) REFERENCES searches(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_comparisons_search_created
    ON comparisons(search_id, created_at DESC);
"""


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(UTC)


def compute_is_stale(scraped_at: datetime, stale_after_days: int) -> bool:
    """Check whether supplier scrape timestamp exceeded freshness threshold."""
    ts = scraped_at if scraped_at.tzinfo else scraped_at.replace(tzinfo=UTC)
    return utcnow() - ts > timedelta(days=stale_after_days)


class Database:
    """Async SQLite storage facade."""

    def __init__(self, db_path: Path, stale_after_days: int = 7) -> None:
        self.db_path = db_path
        self.stale_after_days = stale_after_days

    @asynccontextmanager
    async def _connect(self) -> AsyncIterator[aiosqlite.Connection]:
        async with aiosqlite.connect(str(self.db_path)) as conn:
            conn.row_factory = aiosqlite.Row
            await conn.execute("PRAGMA foreign_keys = ON;")
            yield conn

    async def init_db(self) -> None:
        """Create tables, migrate legacy searches to user_id, and ensure demo account."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with self._connect() as conn:
            await conn.executescript(SCHEMA_SQL)
            cursor = await conn.execute("PRAGMA table_info(searches)")
            cols = {row["name"] for row in await cursor.fetchall()}
            if "user_id" not in cols:
                await conn.execute(
                    "ALTER TABLE searches ADD COLUMN user_id TEXT NOT NULL DEFAULT ''"
                )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_searches_user_created "
                "ON searches(user_id, created_at DESC)"
            )
            await conn.commit()

        demo = await self.ensure_demo_user()
        async with self._connect() as conn:
            await conn.execute(
                "UPDATE searches SET user_id = ? WHERE user_id = ''",
                (demo["id"],),
            )
            await conn.commit()

    @staticmethod
    def _row_to_user(row: aiosqlite.Row | None) -> dict[str, Any] | None:
        if not row:
            return None
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "password_hash": row["password_hash"],
            "is_active": bool(row["is_active"]),
            "is_admin": bool(row["is_admin"]),
            "is_demo": bool(row["is_demo"]),
            "created_at": row["created_at"],
        }

    async def ensure_demo_user(
        self,
        username: str = "demo",
        display_name: str = "Демо (HoReCa)",
    ) -> dict[str, Any]:
        """Ensure a shared active demo user exists and return its record."""
        existing = await self.get_user_by_username(username)
        if existing:
            return existing
        from backend.auth import generate_password, hash_password

        return await self.create_user(
            username=username,
            display_name=display_name,
            password_hash=hash_password(generate_password()),
            is_admin=False,
            is_demo=True,
        )

    async def ensure_admin_user(
        self,
        username: str,
        display_name: str,
        password_hash: str,
    ) -> dict[str, Any]:
        """Ensure an active admin user exists (updates role/password if already present)."""
        existing = await self.get_user_by_username(username)
        if existing:
            async with self._connect() as conn:
                await conn.execute(
                    "UPDATE users SET is_admin = 1, is_active = 1, password_hash = ? WHERE id = ?",
                    (password_hash, existing["id"]),
                )
                await conn.commit()
            updated = await self.get_user_by_id(existing["id"])
            assert updated is not None
            return updated
        return await self.create_user(
            username=username,
            display_name=display_name,
            password_hash=password_hash,
            is_admin=True,
            is_demo=False,
        )

    async def create_user(
        self,
        username: str,
        display_name: str,
        password_hash: str,
        is_admin: bool = False,
        is_demo: bool = False,
    ) -> dict[str, Any]:
        """Insert a new user and return the created record."""
        uid = uuid.uuid4().hex[:12]
        now = utcnow().isoformat()
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO users (
                    id, username, display_name, password_hash,
                    is_active, is_admin, is_demo, created_at
                ) VALUES (?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    uid,
                    username.strip().lower(),
                    display_name.strip() or username,
                    password_hash,
                    1 if is_admin else 0,
                    1 if is_demo else 0,
                    now,
                ),
            )
            await conn.commit()
        user = await self.get_user_by_id(uid)
        assert user is not None
        return user

    async def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        """Fetch user row by normalized lowercase username."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username.strip().lower(),),
            )
            row = await cursor.fetchone()
        return self._row_to_user(row)

    async def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        """Fetch user row by user ID."""
        async with self._connect() as conn:
            cursor = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = await cursor.fetchone()
        return self._row_to_user(row)

    async def list_users(self) -> list[dict[str, Any]]:
        """List all users along with their saved search counts."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                """
                SELECT u.id, u.username, u.display_name, u.is_active,
                       u.is_admin, u.is_demo, u.created_at,
                       COUNT(s.id) AS searches_count
                FROM users u
                LEFT JOIN searches s ON s.user_id = u.id
                GROUP BY u.id
                ORDER BY u.is_admin DESC, u.is_demo DESC, u.created_at DESC
                """
            )
            rows = await cursor.fetchall()
        return [
            {
                "id": row["id"],
                "username": row["username"],
                "display_name": row["display_name"],
                "is_active": bool(row["is_active"]),
                "is_admin": bool(row["is_admin"]),
                "is_demo": bool(row["is_demo"]),
                "searches_count": row["searches_count"] or 0,
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    async def set_user_active(self, user_id: str, is_active: bool) -> None:
        """Activate or deactivate user; revokes active sessions on deactivation."""
        async with self._connect() as conn:
            await conn.execute(
                "UPDATE users SET is_active = ? WHERE id = ?",
                (1 if is_active else 0, user_id),
            )
            if not is_active:
                await conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            await conn.commit()

    async def set_user_password(
        self,
        user_id: str,
        password_hash: str,
        keep_token_hash: str | None = None,
    ) -> None:
        """Update password hash and revoke old sessions (optionally keeping current one)."""
        async with self._connect() as conn:
            await conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )
            if keep_token_hash:
                await conn.execute(
                    "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                    (user_id, keep_token_hash),
                )
            else:
                await conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            await conn.commit()

    async def delete_user(self, user_id: str) -> bool:
        """Delete user, sessions, and owned searches."""
        async with self._connect() as conn:
            await conn.execute("DELETE FROM searches WHERE user_id = ?", (user_id,))
            cur = await conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            await conn.commit()
            return cur.rowcount > 0

    async def create_session(
        self,
        token_hash_val: str,
        user_id: str,
        expires_at: str,
        ip: str = "",
        user_agent: str = "",
    ) -> None:
        """Persist a hashed session token with expiry."""
        now = utcnow().isoformat()
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO sessions (token_hash, user_id, expires_at, ip, user_agent, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (token_hash_val, user_id, expires_at, ip[:64], user_agent[:255], now),
            )
            await conn.commit()

    async def get_session_user(self, token_hash_val: str) -> dict[str, Any] | None:
        """Return active user for valid non-expired session token hash, else None."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                """
                SELECT u.*, s.expires_at
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash_val,),
            )
            row = await cursor.fetchone()
            if not row:
                return None
            expires_at = datetime.fromisoformat(row["expires_at"])
            exp_utc = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=UTC)
            if exp_utc <= utcnow() or not bool(row["is_active"]):
                await conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash_val,))
                await conn.commit()
                return None
        return self._row_to_user(row)

    async def delete_session(self, token_hash_val: str) -> None:
        """Invalidate a session by token hash."""
        async with self._connect() as conn:
            await conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash_val,))
            await conn.commit()

    async def create_search(
        self,
        category: str,
        city: str,
        requirements: list[str],
        sources: list[SourceType],
        is_preset: bool = False,
        search_id: str | None = None,
        user_id: str = "",
    ) -> str:
        """Insert a new search row in pending state and return its ID."""
        sid = search_id or uuid.uuid4().hex[:12]
        now = utcnow().isoformat()
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO searches (
                    id, user_id, category, city, requirements_json, sources_json,
                    status, error_message, stats_json, created_at, completed_at, is_preset
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, '{}', ?, NULL, ?)
                """,
                (
                    sid,
                    user_id,
                    category,
                    city,
                    json.dumps(requirements, ensure_ascii=False),
                    json.dumps(sources, ensure_ascii=False),
                    "pending",
                    now,
                    1 if is_preset else 0,
                ),
            )
            await conn.commit()
        return sid

    async def update_search_status(
        self,
        search_id: str,
        status: SearchStatus,
        error_message: str | None = None,
        stats: dict[str, Any] | None = None,
    ) -> None:
        """Update status, optional error message, stats, and completion timestamp."""
        completed_at = utcnow().isoformat() if status in ("completed", "failed") else None
        async with self._connect() as conn:
            if stats is not None:
                await conn.execute(
                    """
                    UPDATE searches
                    SET status = ?, error_message = ?, stats_json = ?,
                        completed_at = COALESCE(?, completed_at)
                    WHERE id = ?
                    """,
                    (
                        status,
                        error_message,
                        json.dumps(stats, ensure_ascii=False),
                        completed_at,
                        search_id,
                    ),
                )
            else:
                await conn.execute(
                    """
                    UPDATE searches
                    SET status = ?, error_message = ?,
                        completed_at = COALESCE(?, completed_at)
                    WHERE id = ?
                    """,
                    (status, error_message, completed_at, search_id),
                )
            await conn.commit()

    async def reset_search_for_refresh(
        self, search_id: str, user_id: str | None = None
    ) -> bool:
        """Delete previous suppliers/comparisons and set search back to pending."""
        async with self._connect() as conn:
            if user_id is not None:
                cur = await conn.execute(
                    "SELECT id FROM searches WHERE id = ? AND user_id = ?",
                    (search_id, user_id),
                )
                if not await cur.fetchone():
                    return False
            await conn.execute("DELETE FROM comparisons WHERE search_id = ?", (search_id,))
            await conn.execute("DELETE FROM suppliers WHERE search_id = ?", (search_id,))
            await conn.execute(
                """
                UPDATE searches
                SET status = 'pending', error_message = NULL, stats_json = '{}', completed_at = NULL
                WHERE id = ?
                """,
                (search_id,),
            )
            await conn.commit()
        return True

    async def count_active_searches(self, user_id: str) -> int:
        """Count pending/running searches for a user (concurrency quota input)."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT COUNT(*) FROM searches "
                "WHERE user_id = ? AND status IN ('pending', 'running')",
                (user_id,),
            )
            row = await cursor.fetchone()
        return row[0] if row else 0

    async def list_searches(
        self, user_id: str | None = None, limit: int = 30
    ) -> list[SearchSummaryResponse]:
        """List recent searches for a user (or all if user_id is None) with counts."""
        where_clause = "WHERE s.user_id = ?" if user_id is not None else ""
        params: tuple[Any, ...] = (user_id, limit) if user_id is not None else (limit,)
        async with self._connect() as conn:
            cursor = await conn.execute(
                f"""
                SELECT s.*,
                       COALESCE(
                           SUM(
                               CASE
                                   WHEN json_extract(sup.card_json, '$.fetch_status') = 'ok'
                                   THEN 1
                                   ELSE 0
                               END
                           ),
                           0
                       ) AS suppliers_count,
                       MAX(
                           CASE
                               WHEN json_extract(sup.card_json, '$.fetch_status') = 'ok'
                               THEN sup.score
                               ELSE NULL
                           END
                       ) AS top_score
                FROM searches s
                LEFT JOIN suppliers sup ON sup.search_id = s.id
                {where_clause}
                GROUP BY s.id
                ORDER BY s.is_preset DESC, s.created_at DESC
                LIMIT ?
                """,
                params,
            )
            rows = await cursor.fetchall()

        return [
            SearchSummaryResponse(
                id=row["id"],
                category=row["category"],
                city=row["city"],
                requirements=json.loads(row["requirements_json"]),
                sources=json.loads(row["sources_json"]),
                status=row["status"],
                error_message=row["error_message"],
                stats=json.loads(row["stats_json"] or "{}"),
                suppliers_count=row["suppliers_count"] or 0,
                top_score=row["top_score"],
                is_preset=bool(row["is_preset"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                completed_at=(
                    datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None
                ),
            )
            for row in rows
        ]

    async def get_search(
        self, search_id: str, user_id: str | None = None
    ) -> SearchDetailResponse | None:
        """Fetch full search metadata, suppliers sorted by score, and saved comparisons."""
        async with self._connect() as conn:
            if user_id is not None:
                cursor = await conn.execute(
                    "SELECT * FROM searches WHERE id = ? AND user_id = ?",
                    (search_id, user_id),
                )
            else:
                cursor = await conn.execute("SELECT * FROM searches WHERE id = ?", (search_id,))
            row = await cursor.fetchone()
        if not row:
            return None

        suppliers = await self.list_suppliers_for_search(search_id, target_city=row["city"])
        comparisons = await self.list_comparisons_for_search(search_id)
        return SearchDetailResponse(
            id=row["id"],
            category=row["category"],
            city=row["city"],
            requirements=json.loads(row["requirements_json"]),
            sources=json.loads(row["sources_json"]),
            status=row["status"],
            error_message=row["error_message"],
            stats=json.loads(row["stats_json"] or "{}"),
            is_preset=bool(row["is_preset"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            completed_at=(
                datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None
            ),
            suppliers=suppliers,
            comparisons=comparisons,
        )

    def _hydrate_supplier_row(
        self, row: aiosqlite.Row, target_city: str | None = None
    ) -> SupplierCard:
        raw_json = row["card_json"]
        card = SupplierCard.model_validate_json(raw_json)
        card.status = row["status"]
        card.notes = row["notes"]
        card.is_stale = compute_is_stale(card.scraped_at, self.stale_after_days)
        if target_city and '"region_match":' not in raw_json:
            apply_region_tiering(card, target_city)
        if card.address:
            if (
                card.dadata
                and card.dadata.address
                and re.search(r"[A-Za-z]", card.address)
                and any(
                    m in card.dadata.address.lower()
                    for m in ("ул", "пр-т", "просп", "тракт", "пер ", "ш ", "д.")
                )
            ):
                card.address = card.dadata.address
            else:
                card.address = localize_ru_address(card.address)
        if card.delivery_terms and card.delivery_terms.startswith("Склад / точка: "):
            raw_point = card.delivery_terms.removeprefix("Склад / точка: ")
            card.delivery_terms = f"Склад / точка: {localize_ru_address(raw_point) or raw_point}"
        if card.reputation:
            for src in card.reputation.sources:
                src.url = unwrap_review_url(src.url)
                src.title = human_review_source_title(src.url, src.title)
            for sn in card.reputation.snippets:
                if sn.url:
                    sn.url = unwrap_review_url(sn.url)
        return card

    async def save_supplier(self, card: SupplierCard) -> None:
        """Insert or replace a supplier card."""
        now = utcnow().isoformat()
        payload = card.model_dump_json()
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO suppliers (
                    id, search_id, source_type, domain, source_url,
                    company_name, inn, score, status, notes,
                    card_json, scraped_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    source_url = excluded.source_url,
                    company_name = excluded.company_name,
                    inn = excluded.inn,
                    score = excluded.score,
                    status = excluded.status,
                    notes = excluded.notes,
                    card_json = excluded.card_json,
                    scraped_at = excluded.scraped_at,
                    updated_at = excluded.updated_at
                """,
                (
                    card.id,
                    card.search_id,
                    card.source_type,
                    card.domain,
                    card.source_url,
                    card.company_name,
                    card.inn,
                    card.score,
                    card.status,
                    card.notes,
                    payload,
                    card.scraped_at.isoformat(),
                    now,
                ),
            )
            await conn.commit()

    async def update_supplier_card(self, card: SupplierCard) -> None:
        """Persist refreshed supplier card while preserving workflow status/notes."""
        await self.save_supplier(card)

    async def patch_supplier_meta(
        self,
        supplier_id: str,
        status: SupplierStatus | None = None,
        notes: str | None = None,
        user_id: str | None = None,
    ) -> SupplierCard | None:
        """Update buyer workflow status and/or notes on a supplier."""
        existing = await self.get_supplier(supplier_id, user_id=user_id)
        if not existing:
            return None

        new_status = status if status is not None else existing.status
        new_notes = notes if notes is not None else existing.notes
        existing.status = new_status
        existing.notes = new_notes
        now = utcnow().isoformat()

        async with self._connect() as conn:
            await conn.execute(
                """
                UPDATE suppliers
                SET status = ?, notes = ?, card_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_status, new_notes, existing.model_dump_json(), now, supplier_id),
            )
            await conn.commit()
        return await self.get_supplier(supplier_id, user_id=user_id)

    async def get_supplier(
        self, supplier_id: str, user_id: str | None = None
    ) -> SupplierCard | None:
        """Return a single supplier card by ID (scoped by user_id when provided)."""
        async with self._connect() as conn:
            if user_id is not None:
                cursor = await conn.execute(
                    """
                    SELECT sup.*, s.city AS target_city
                    FROM suppliers sup
                    JOIN searches s ON s.id = sup.search_id
                    WHERE sup.id = ? AND s.user_id = ?
                    """,
                    (supplier_id, user_id),
                )
            else:
                cursor = await conn.execute(
                    """
                    SELECT sup.*, s.city AS target_city
                    FROM suppliers sup
                    JOIN searches s ON s.id = sup.search_id
                    WHERE sup.id = ?
                    """,
                    (supplier_id,),
                )
            row = await cursor.fetchone()
        if not row:
            return None
        return self._hydrate_supplier_row(row, target_city=row["target_city"])

    async def list_suppliers_for_search(
        self, search_id: str, target_city: str | None = None
    ) -> list[SupplierCard]:
        """Return all supplier cards for a search sorted by score descending."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM suppliers WHERE search_id = ? ORDER BY score DESC, company_name ASC",
                (search_id,),
            )
            rows = await cursor.fetchall()
        return [self._hydrate_supplier_row(row, target_city=target_city) for row in rows]

    async def save_comparison(self, compare: CompareResponse) -> None:
        """Persist a side-by-side comparison verdict."""
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO comparisons (id, search_id, supplier_ids_json, result_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    compare.id,
                    compare.search_id,
                    json.dumps(compare.supplier_ids, ensure_ascii=False),
                    compare.model_dump_json(),
                    compare.created_at.isoformat(),
                ),
            )
            await conn.commit()

    async def list_comparisons_for_search(self, search_id: str) -> list[CompareResponse]:
        """Return saved comparisons for a search, newest first."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT result_json FROM comparisons WHERE search_id = ? "
                "ORDER BY created_at DESC LIMIT 10",
                (search_id,),
            )
            rows = await cursor.fetchall()
        return [CompareResponse.model_validate_json(row["result_json"]) for row in rows]
