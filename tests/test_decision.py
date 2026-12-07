"""Unit tests for RFQ missing-fields logic and category awareness."""

from __future__ import annotations

from datetime import UTC, datetime

from backend.pipeline.decision import compute_missing_fields
from backend.pipeline.scorer import score_supplier
from backend.schemas import SupplierCard


def _make_card() -> SupplierCard:
    bd = score_supplier(
        "manufacturer",
        "Москва",
        ["Москва"],
        ["+7 (495) 111-22-33"],
        [],
        [],
        "По Москве за 1 день",
        None,
        None,
        [],
        None,
    )
    return SupplierCard(
        id="c1",
        search_id="s1",
        source_type="web",
        source_label="Web",
        source_url="https://example.ru",
        domain="example.ru",
        company_name="ТестПак",
        supplier_type="manufacturer",
        delivery_terms="По Москве за 1 день",
        score=bd.total,
        score_breakdown=bd,
        scraped_at=datetime.now(UTC),
    )


def test_missing_fields_packaging_excludes_mercury() -> None:
    card = _make_card()
    missing = compute_missing_fields(card, "Москва", category="упаковка для суши оптом")
    joined = " ".join(missing)
    assert "Меркурий" not in joined
    assert "ЭДО" in joined
    assert all("доставки" not in m for m in missing)


def test_missing_fields_fish_includes_mercury() -> None:
    card = _make_card()
    missing = compute_missing_fields(
        card, "Казань", category="лосось охлажденный оптом для ресторанов"
    )
    joined = " ".join(missing)
    assert "Меркурий/ВСД" in joined
