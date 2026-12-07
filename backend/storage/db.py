"""Async SQLite repository (WAL mode) for searches, suppliers, and comparisons."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiosqlite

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

CREATE TABLE IF NOT EXISTS searches (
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
        """Create parent folder and initialize tables and indexes."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with self._connect() as conn:
            await conn.executescript(SCHEMA_SQL)
            await conn.commit()

    async def create_search(
        self,
        category: str,
        city: str,
        requirements: list[str],
        sources: list[SourceType],
        is_preset: bool = False,
        search_id: str | None = None,
    ) -> str:
        """Insert a new search row in pending state and return its ID."""
        sid = search_id or uuid.uuid4().hex[:12]
        now = utcnow().isoformat()
        async with self._connect() as conn:
            await conn.execute(
                """
                INSERT INTO searches (
                    id, category, city, requirements_json, sources_json,
                    status, error_message, stats_json, created_at, completed_at, is_preset
                ) VALUES (?, ?, ?, ?, ?, ?, NULL, '{}', ?, NULL, ?)
                """,
                (
                    sid,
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

    async def reset_search_for_refresh(self, search_id: str) -> None:
        """Delete previous suppliers/comparisons and set search back to pending."""
        async with self._connect() as conn:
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

    async def list_searches(self, limit: int = 30) -> list[SearchSummaryResponse]:
        """List recent searches with supplier counts and top score."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                """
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
                GROUP BY s.id
                ORDER BY s.is_preset DESC, s.created_at DESC
                LIMIT ?
                """,
                (limit,),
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

    async def get_search(self, search_id: str) -> SearchDetailResponse | None:
        """Fetch full search metadata, suppliers sorted by score, and saved comparisons."""
        async with self._connect() as conn:
            cursor = await conn.execute("SELECT * FROM searches WHERE id = ?", (search_id,))
            row = await cursor.fetchone()
        if not row:
            return None

        suppliers = await self.list_suppliers_for_search(search_id)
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

    def _hydrate_supplier_row(self, row: aiosqlite.Row) -> SupplierCard:
        card = SupplierCard.model_validate_json(row["card_json"])
        card.status = row["status"]
        card.notes = row["notes"]
        card.is_stale = compute_is_stale(card.scraped_at, self.stale_after_days)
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
    ) -> SupplierCard | None:
        """Update buyer workflow status and/or notes on a supplier."""
        existing = await self.get_supplier(supplier_id)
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
        return await self.get_supplier(supplier_id)

    async def get_supplier(self, supplier_id: str) -> SupplierCard | None:
        """Return a single supplier card by ID."""
        async with self._connect() as conn:
            cursor = await conn.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,))
            row = await cursor.fetchone()
        if not row:
            return None
        return self._hydrate_supplier_row(row)

    async def list_suppliers_for_search(self, search_id: str) -> list[SupplierCard]:
        """Return all supplier cards for a search sorted by score descending."""
        async with self._connect() as conn:
            cursor = await conn.execute(
                "SELECT * FROM suppliers WHERE search_id = ? ORDER BY score DESC, company_name ASC",
                (search_id,),
            )
            rows = await cursor.fetchall()
        return [self._hydrate_supplier_row(row) for row in rows]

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
