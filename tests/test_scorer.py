"""Unit tests for deterministic 0-100 supplier scoring."""

from __future__ import annotations

from backend.pipeline.scorer import score_supplier
from backend.schemas import DaDataProfile


def test_full_score_reaches_100() -> None:
    profile = DaDataProfile(
        inn="7707449675",
        short_name='ООО "ПАКСТАР МАРКЕТ"',
        status="ACTIVE",
        age_years=5.2,
        address="г Москва, ул Примерная, д 1",
        match_method="inn_exact",
    )
    bd = score_supplier(
        supplier_type="manufacturer",
        target_city="Москва",
        city_or_regions=["Московская область"],
        phones=["+7 (495) 111-22-33"],
        emails=["sales@pakstar.ru"],
        messengers=["https://t.me/pakstar"],
        delivery_terms="Бесплатно от 5000 руб",
        min_order="от 3000 руб",
        price_info="от 15 ₽/шт",
        certificates_and_compliance=["ХАССП", "ЭДО"],
        dadata=profile,
        requirements=["ЭДО"],
    )
    assert bd.total == 100
    assert bd.risk_flags == []


def test_liquidating_entity_gets_penalty_and_flag() -> None:
    profile = DaDataProfile(
        inn="7707449675",
        status="LIQUIDATING",
        age_years=6.0,
        match_method="inn_exact",
    )
    bd = score_supplier(
        supplier_type="wholesaler",
        target_city="Казань",
        city_or_regions=["Казани"],
        phones=["+7 (843) 200-00-00"],
        emails=[],
        messengers=[],
        delivery_terms="По Казани",
        min_order=None,
        price_info=None,
        certificates_and_compliance=[],
        dadata=profile,
    )
    # 20 (type) + 15 (region) + 10 (phone) + 10 (delivery) + 4 (age>=3) - 40 (penalty) = 19
    assert bd.total == 19
    assert any("ликвидации" in f for f in bd.risk_flags)


def test_missing_requirement_adds_risk_flag() -> None:
    bd = score_supplier(
        supplier_type="distributor",
        target_city="Екатеринбург",
        city_or_regions=["Екатеринбурга"],
        phones=[],
        emails=[],
        messengers=[],
        delivery_terms=None,
        min_order=None,
        price_info=None,
        certificates_and_compliance=["ГОСТ"],
        dadata=None,
        requirements=["Меркурий"],
    )
    assert any("Нет прямых контактов" in f for f in bd.risk_flags)
    assert any("Меркурий" in f for f in bd.risk_flags)


def test_semantic_requirements_delivery_and_moq() -> None:
    bd = score_supplier(
        supplier_type="manufacturer",
        target_city="Москва",
        city_or_regions=["Москва"],
        phones=["+7 (495) 100-00-00"],
        emails=[],
        messengers=[],
        delivery_terms="Курьером на следующий рабочий день при заказе до 15:00",
        min_order="от 1 коробки",
        price_info=None,
        certificates_and_compliance=[],
        dadata=None,
        requirements=["доставка", "мелкий опт"],
    )
    assert bd.risk_flags == []


def test_rating_bonus_adds_points_within_legal_cap() -> None:
    without_rating = score_supplier(
        "wholesaler",
        "Самара",
        ["Самара"],
        ["+7 (846) 200-00-00"],
        [],
        [],
        None,
        None,
        None,
        [],
        None,
    )
    with_rating = score_supplier(
        "wholesaler",
        "Самара",
        ["Самара"],
        ["+7 (846) 200-00-00"],
        [],
        [],
        None,
        None,
        None,
        [],
        None,
        rating=4.7,
        reviews_count=42,
    )
    assert with_rating.total == without_rating.total + 4
    assert any("рейтинг 4.7" in c.reason for c in with_rating.components)


def test_telegram_entity_kind_scoring() -> None:
    from backend.schemas import VerifiedTelegramContact

    channel_bd = score_supplier(
        "distributor",
        "Воронеж",
        ["Воронеж"],
        [],
        [],
        ["https://t.me/gfcrussia"],
        None,
        None,
        None,
        [],
        None,
        telegram_contacts=[
            VerifiedTelegramContact(
                url="https://t.me/gfcrussia",
                handle="gfcrussia",
                kind="channel",
                title="GFC",
                can_dm=False,
            )
        ],
    )
    person_bd = score_supplier(
        "distributor",
        "Воронеж",
        ["Воронеж"],
        [],
        [],
        ["https://t.me/Gross_Food_manager"],
        None,
        None,
        None,
        [],
        None,
        telegram_contacts=[
            VerifiedTelegramContact(
                url="https://t.me/Gross_Food_manager",
                handle="Gross_Food_manager",
                kind="person",
                title="Виктор",
                can_dm=True,
            )
        ],
    )
    assert any("TG-канал (только чтение)" in c.reason for c in channel_bd.components)
    assert any("личный TG" in c.reason for c in person_bd.components)
    assert person_bd.total == channel_bd.total + 4


def test_region_match_classification_and_flags() -> None:
    base = dict(
        supplier_type="wholesaler",
        phones=["+7 900 000-00-00"],
        emails=[],
        messengers=[],
        min_order=None,
        price_info=None,
        certificates_and_compliance=[],
        dadata=None,
        requirements=[],
    )
    local = score_supplier(
        target_city="Владивосток", city_or_regions=["Владивосток"], delivery_terms=None, **base
    )
    assert local.region_match == "local"
    assert not any("не подтверждена" in f for f in local.risk_flags)

    federal = score_supplier(
        target_city="Владивосток",
        city_or_regions=["Санкт-Петербург"],
        delivery_terms=None,
        **base,
    )
    assert federal.region_match == "federal"
    assert any("доставка в г. Владивосток не подтверждена" in f for f in federal.risk_flags)

    unknown = score_supplier(
        target_city="Владивосток", city_or_regions=[], delivery_terms=None, **base
    )
    assert unknown.region_match == "unknown"
    assert any("Регион работы не ясен" in f for f in unknown.risk_flags)

    # Regional aliases match locally even without DaData
    moscow_oblast = score_supplier(
        target_city="Москва", city_or_regions=["Московская область"], delivery_terms=None, **base
    )
    assert moscow_oblast.region_match == "local"

    spb_alias = score_supplier(
        target_city="Санкт-Петербург",
        city_or_regions=["СПб и Лен. область"],
        delivery_terms=None,
        **base,
    )
    assert spb_alias.region_match == "local"

    # Short city stem "Чита" must not falsely match "читайте прайс"
    chita_false_positive = score_supplier(
        target_city="Чита",
        city_or_regions=[],
        delivery_terms="Читайте подробности доставки на сайте, отправка по РФ",
        **base,
    )
    assert chita_false_positive.region_match == "federal"
