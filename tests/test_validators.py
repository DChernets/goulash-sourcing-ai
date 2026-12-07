"""Unit tests for deterministic validators, normalizers, and deduplication."""

from __future__ import annotations

from datetime import UTC, datetime

from backend.connectors.web_discovery import classify_domain
from backend.pipeline.crawler import BOT_PROTECTION_MARKERS
from backend.pipeline.extractor import ExtractedEvidenceQuoteRaw, ExtractedSupplierRaw
from backend.pipeline.scorer import score_supplier
from backend.pipeline.validators import (
    clean_price_info,
    deduplicate_cards,
    normalize_emails,
    normalize_messengers,
    normalize_phones,
    validate_and_clean_extraction,
    validate_inn,
    verify_evidence_quote,
)
from backend.schemas import SupplierCard


def _make_valid_12_inn(prefix10: str) -> str:
    nums = [int(c) for c in prefix10]
    w11 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    d11 = sum(w * d for w, d in zip(w11, nums, strict=True)) % 11 % 10
    nums.append(d11)
    w12 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    d12 = sum(w * d for w, d in zip(w12, nums, strict=True)) % 11 % 10
    return f"{prefix10}{d11}{d12}"


def test_validate_inn() -> None:
    assert validate_inn("7707449675") == "7707449675"
    assert validate_inn("7729 409 940") == "7729409940"
    valid_12 = _make_valid_12_inn("5001007322")
    assert validate_inn(valid_12) == valid_12

    assert validate_inn("7707449676") is None
    assert validate_inn("0000000000") is None
    assert validate_inn("111111111111") is None
    assert validate_inn("12345") is None
    assert validate_inn(None) is None


def test_verify_evidence_quote() -> None:
    source = (
        "ООО «ПАКСТАР МАРКЕТ», ИНН 7707449675. "
        "Доставка бесплатная при сумме заказа от 5000 рублей. "
        "Сертификаты соответствия и приёмка через Меркурий."
    )
    assert verify_evidence_quote("ИНН 7707449675", source) is True
    assert verify_evidence_quote("приемка через Меркурий", source) is True
    assert verify_evidence_quote("Доставка бесплатная при заказе от 5000 рублей", source) is True
    assert verify_evidence_quote("Минимальный заказ 100 тонн", source) is False
    assert verify_evidence_quote("ок", source) is False


def test_clean_price_info() -> None:
    assert clean_price_info("от 110 ₽/кг") == "от 110 ₽/кг"
    assert clean_price_info("450-520 руб/кг") == "450-520 руб/кг"
    assert clean_price_info("Прайс по запросу") == "Прайс по запросу"
    assert clean_price_info("по выгодной оптовой цене") is None
    assert clean_price_info("Гибкая политика цен позволяет купить оптом") is None
    assert clean_price_info(None) is None


def test_normalize_phones_emails_messengers() -> None:
    phones = normalize_phones(
        [
            "88003500109",
            "+7 800 350-01-09",
            "8 (800) 350-01-09",
            "84951234567",
            "+7 (495) 123-45-67",
            "123",
        ]
    )
    assert phones == ["8 (800) 350-01-09", "+7 (495) 123-45-67"]

    emails = normalize_emails(["Info@Test.RU ", "info@test.ru", "not-an-email"])
    assert emails == ["info@test.ru"]

    messengers = normalize_messengers(
        ["@pakstar_bot", "https://t.me/pakstar_bot/", "wa.me/79001112233"]
    )
    assert messengers == ["https://t.me/pakstar_bot", "https://wa.me/79001112233"]


def test_validate_and_clean_rejects_hallucinated_inn() -> None:
    raw = ExtractedSupplierRaw(
        company_name="ТестФуд",
        legal_name="ООО «ТестФуд»",
        inn="7707449675",  # valid checksum, NOT in source text!
        is_relevant_supplier=True,
        supplier_type="wholesaler",
        price_info="по выгодной цене",
        evidence_quotes=[
            ExtractedEvidenceQuoteRaw(
                field="inn",
                quote="ИНН 7707449675",
                source_url="https://example.ru/contacts",
            ),
            ExtractedEvidenceQuoteRaw(
                field="delivery_terms",
                quote="Доставка по Москве на следующий день",
                source_url="https://example.ru/delivery",
            ),
        ],
    )
    cleaned = validate_and_clean_extraction(
        raw=raw,
        full_source_text="Компания ТестФуд. Доставка по Москве на следующий день.",
        base_url="https://example.ru",
        domain="example.ru",
    )
    assert cleaned.inn is None
    assert cleaned.price_info is None
    assert cleaned.evidence_quotes[0].verified is False
    assert cleaned.evidence_quotes[1].verified is True


def test_deduplicate_cards_merges_by_phone() -> None:
    bd1 = score_supplier(
        "manufacturer",
        "Москва",
        ["Москва"],
        ["+7 (495) 111-22-33"],
        ["a@a.ru"],
        [],
        "по Москве",
        None,
        "от 200 ₽/кг",
        [],
        None,
    )
    bd2 = score_supplier(
        "wholesaler",
        "Москва",
        ["Москва"],
        ["+7 (495) 111-22-33"],
        [],
        [],
        None,
        "от 5000 руб",
        None,
        [],
        None,
    )
    now = datetime.now(UTC)
    c1 = SupplierCard(
        id="1",
        search_id="s1",
        source_type="web",
        source_label="Web",
        source_url="https://a.ru",
        domain="a.ru",
        company_name="A",
        phones=["+7 (495) 111-22-33"],
        emails=["a@a.ru"],
        delivery_terms="по Москве",
        price_info="от 200 ₽/кг",
        supplier_type="manufacturer",
        score=bd1.total,
        score_breakdown=bd1,
        scraped_at=now,
    )
    c2 = SupplierCard(
        id="2",
        search_id="s1",
        source_type="web",
        source_label="Web",
        source_url="https://b.ru",
        domain="b.ru",
        company_name="A Опт",
        inn="7707449675",
        phones=["+7 (495) 111-22-33"],
        min_order="от 5000 руб",
        supplier_type="wholesaler",
        score=bd2.total,
        score_breakdown=bd2,
        scraped_at=now,
    )
    deduped = deduplicate_cards([c1, c2])
    assert len(deduped) == 1
    assert deduped[0].inn == "7707449675"
    assert deduped[0].min_order == "от 5000 руб"
    assert deduped[0].price_info == "от 200 ₽/кг"


def test_validate_rejects_hallucinated_contacts() -> None:
    raw = ExtractedSupplierRaw(
        company_name="РеалСыр",
        is_relevant_supplier=True,
        supplier_type="wholesaler",
        phones=["+7 (495) 999-88-77", "+7 (495) 111-22-33"],
        emails=["fake@hallucinated.ru", "sales@realcheese.ru"],
        messengers=[
            "https://t.me/fake_invented_bot",
            "@real_cheese_sales",
            "https://t.me/share?url=https://realcheese.ru",
            "tg://resolve?domain=real_cheese_support",
            "https://api.whatsapp.com/send?phone=79995554433",
        ],
    )
    source = (
        "ООО РеалСыр. Звоните +7 495 111-22-33 или пишите sales@realcheese.ru, "
        "Telegram: @real_cheese_sales."
    )
    cleaned = validate_and_clean_extraction(
        raw=raw,
        full_source_text=source,
        base_url="https://realcheese.ru",
        domain="realcheese.ru",
        dom_messengers=["https://t.me/real_cheese_support", "https://wa.me/79995554433"],
    )
    assert cleaned.phones == ["+7 (495) 111-22-33"]
    assert cleaned.emails == ["sales@realcheese.ru"]
    assert "https://t.me/real_cheese_sales" in cleaned.messengers
    assert "https://t.me/real_cheese_support" in cleaned.messengers
    assert "https://wa.me/79995554433" in cleaned.messengers
    assert not any("fake_invented_bot" in m for m in cleaned.messengers)
    assert not any("t.me/share" in m for m in cleaned.messengers)


def test_classify_domain_filters_aggregators_and_vk_ru() -> None:
    for excluded in ("vk.ru", "yandex.ru", "2gis.ru", "optlist.ru", "e1.ru"):
        assert classify_domain(excluded) == "social_or_media"
    assert classify_domain("supl.biz") == "b2b_catalog"
    assert classify_domain("prodservice.ru") == "direct_site"
    assert any("ddos-guard" in m for m in BOT_PROTECTION_MARKERS)
