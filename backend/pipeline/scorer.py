"""Deterministic 0-100 supplier scoring with transparent per-component reasons."""

from __future__ import annotations

from backend.pipeline.region_filter import (
    clean_city_or_regions,
    has_nationwide_ru_delivery,
    text_matches_city,
)
from backend.schemas import (
    DaDataProfile,
    ScoreBreakdown,
    ScoreComponent,
    SupplierCard,
    SupplierReputation,
    SupplierType,
    VerifiedTelegramContact,
)

TYPE_POINTS: dict[SupplierType, tuple[int, str]] = {
    "manufacturer": (20, "Производитель"),
    "distributor": (20, "Дистрибьютор"),
    "wholesaler": (20, "Оптовый поставщик"),
    "b2b_catalog": (10, "B2B-каталог / маркетплейс"),
    "other": (5, "Прочий B2B-источник"),
    "retail": (0, "Розничный источник"),
}

RISK_STATUSES = {"LIQUIDATING", "LIQUIDATED", "BANKRUPT"}


def _score_region(
    target_city: str,
    city_or_regions: list[str],
    delivery_terms: str | None,
    dadata: DaDataProfile | None,
    address: str | None = None,
) -> tuple[ScoreComponent, str]:
    clean_regions = clean_city_or_regions(city_or_regions)
    haystack = " ".join(
        [
            *clean_regions,
            delivery_terms or "",
            address or "",
            (dadata.address or "") if dadata else "",
        ]
    ).lower().replace("ё", "е")

    if target_city.strip() and text_matches_city(haystack, target_city):
        return (
            ScoreComponent(
                key="region_match",
                label="Регион работы",
                points=15,
                max_points=15,
                reason=f"Подтверждена работа / доставка по г. {target_city}",
            ),
            "local",
        )
    if (
        has_nationwide_ru_delivery(haystack, clean_regions)
        or any(marker in haystack for marker in ("россия", "рф", "вся рф", "снг"))
        or clean_regions
    ):
        return (
            ScoreComponent(
                key="region_match",
                label="Регион работы",
                points=8,
                max_points=15,
                reason="Указана федеральная доставка или другие регионы РФ",
            ),
            "federal",
        )
    return (
        ScoreComponent(
            key="region_match",
            label="Регион работы",
            points=0,
            max_points=15,
            reason="Регион работы явно не указан",
        ),
        "unknown",
    )


def _region_risk_flag(region_match: str, target_city: str) -> str | None:
    if region_match == "federal":
        return (
            f"Поставщик из другого региона РФ: доставка в г. {target_city} "
            "не подтверждена сайтом"
        )
    if region_match == "unknown":
        return f"Регион работы не ясен: доставка в г. {target_city} не подтверждена"
    return None


def apply_region_tiering(card: SupplierCard, target_city: str) -> None:
    """Backfill region_match classification for cards persisted before tiering existed."""
    if not target_city.strip():
        return
    component, match = _score_region(
        target_city, card.city_or_regions, card.delivery_terms, card.dadata, card.address
    )
    breakdown = card.score_breakdown
    breakdown.region_match = match  # type: ignore[assignment]
    components = [c for c in breakdown.components if c.key != "region_match"]
    components.insert(min(1, len(components)), component)
    breakdown.components = components
    flag = _region_risk_flag(match, target_city)
    if flag and flag not in breakdown.risk_flags:
        breakdown.risk_flags.append(flag)


def score_supplier(
    supplier_type: SupplierType,
    target_city: str,
    city_or_regions: list[str],
    phones: list[str],
    emails: list[str],
    messengers: list[str],
    delivery_terms: str | None,
    min_order: str | None,
    price_info: str | None,
    certificates_and_compliance: list[str],
    dadata: DaDataProfile | None,
    requirements: list[str] | None = None,
    product_assortment_summary: str = "",
    rating: float | None = None,
    reviews_count: int | None = None,
    telegram_contacts: list[VerifiedTelegramContact] | None = None,
    reputation: SupplierReputation | None = None,
    address: str | None = None,
) -> ScoreBreakdown:
    """Compute transparent 0-100 deterministic score and risk flags for a supplier."""
    components: list[ScoreComponent] = []
    risk_flags: list[str] = []

    type_pts, type_label = TYPE_POINTS.get(supplier_type, (5, "Прочий"))
    components.append(
        ScoreComponent(
            key="relevance_and_type",
            label="Профиль поставщика",
            points=type_pts,
            max_points=20,
            reason=type_label,
        )
    )

    region_component, region_match = _score_region(
        target_city, city_or_regions, delivery_terms, dadata, address
    )
    components.append(region_component)
    flag = _region_risk_flag(region_match, target_city)
    if flag:
        risk_flags.append(flag)

    has_wa = any("wa.me/" in m.lower() or "whatsapp" in m.lower() for m in messengers)
    tg_list = telegram_contacts or []
    if not messengers:
        messenger_pts = 0
        messenger_label = None
    elif has_wa or not tg_list or any(tc.can_dm for tc in tg_list):
        messenger_pts = 5
        if has_wa and any(tc.can_dm for tc in tg_list):
            messenger_label = "TG/WA"
        elif has_wa:
            messenger_label = "WhatsApp"
        elif any(tc.kind == "person" for tc in tg_list):
            messenger_label = "личный TG"
        elif any(tc.kind == "bot" for tc in tg_list):
            messenger_label = "TG-бот"
        else:
            messenger_label = "TG/WA"
    else:
        messenger_pts = 1
        messenger_label = "TG-канал (только чтение)"

    contact_pts = (10 if phones else 0) + (5 if emails else 0) + messenger_pts
    contact_parts: list[str] = []
    if phones:
        contact_parts.append("телефон")
    if emails:
        contact_parts.append("email")
    if messenger_label:
        contact_parts.append(messenger_label)
    components.append(
        ScoreComponent(
            key="contacts",
            label="Контакты для связи",
            points=contact_pts,
            max_points=20,
            reason=", ".join(contact_parts) if contact_parts else "Контакты не найдены",
        )
    )

    terms_pts = (
        (10 if delivery_terms else 0)
        + (8 if min_order else 0)
        + (7 if price_info else 0)
    )
    terms_parts: list[str] = []
    if delivery_terms:
        terms_parts.append("доставка")
    if min_order:
        terms_parts.append("MOQ")
    if price_info:
        terms_parts.append("цена/прайс")
    components.append(
        ScoreComponent(
            key="commercial_terms",
            label="Коммерческие условия",
            points=terms_pts,
            max_points=25,
            reason=", ".join(terms_parts) if terms_parts else "Условия не раскрыты на сайте",
        )
    )

    legal_pts = 0
    legal_parts: list[str] = []
    if dadata:
        if dadata.status == "ACTIVE":
            legal_pts += 8
            legal_parts.append("ЕГРЮЛ: действующее")
        if dadata.age_years is not None and dadata.age_years >= 3.0:
            legal_pts += 4
            legal_parts.append(f"на рынке {dadata.age_years} лет")
        if dadata.status in RISK_STATUSES:
            risk_flags.append("Юрлицо в стадии ликвидации или банкротства (ЕГРЮЛ)")
    if certificates_and_compliance:
        legal_pts += 8
        legal_parts.append(f"документы ({len(certificates_and_compliance)})")
    if rating is not None and rating >= 4.0 and legal_pts < 20:
        rating_bonus = min(4, 20 - legal_pts)
        legal_pts += rating_bonus
        rev_suffix = f" ({reviews_count} отз.)" if reviews_count else ""
        legal_parts.append(f"рейтинг {rating:.1f}★{rev_suffix}")
    if reputation and reputation.sources:
        if reputation.sentiment == "positive" and legal_pts < 20:
            rep_bonus = min(3, 20 - legal_pts)
            legal_pts += rep_bonus
            legal_parts.append("положительные отзывы")
        elif reputation.sentiment == "mixed":
            legal_parts.append("смешанные отзывы")
        elif reputation.sentiment == "negative":
            reason_tail = reputation.cons[0] if reputation.cons else reputation.summary[:90]
            risk_flags.append(
                f"Негативные отзывы в сети: {reason_tail}"
                if reason_tail
                else "Негативные отзывы в открытых источниках"
            )

    components.append(
        ScoreComponent(
            key="compliance_and_legal",
            label="Надёжность и документы",
            points=legal_pts,
            max_points=20,
            reason=", ".join(legal_parts) if legal_parts else "Нет данных ЕГРЮЛ и сертификатов",
        )
    )

    if not phones and not emails and not messengers:
        risk_flags.append("Нет прямых контактов на сайте")
    if requirements:
        joined_certs = " ".join(certificates_and_compliance)
        joined_all = (
            f"{joined_certs} {delivery_terms or ''} "
            f"{min_order or ''} {product_assortment_summary}"
        ).lower()
        for req in requirements:
            r_low = req.strip().lower()
            if not r_low:
                continue
            if "достав" in r_low:
                satisfied = bool(delivery_terms and delivery_terms.strip())
            elif "мелкий опт" in r_low or "moq" in r_low:
                satisfied = bool(min_order and min_order.strip())
            elif "меркурий" in r_low:
                satisfied = ("меркурий" in joined_all) or ("всд" in joined_all)
            else:
                satisfied = r_low in joined_all
            if not satisfied:
                risk_flags.append(f"Требование \"{req}\" не подтверждено на сайте")

    raw_total = sum(c.points for c in components)
    if dadata and dadata.status in RISK_STATUSES:
        raw_total -= 40
    if reputation and reputation.sources and reputation.sentiment == "negative":
        raw_total -= 8

    total = max(0, min(100, raw_total))
    return ScoreBreakdown(
        total=total, components=components, risk_flags=risk_flags, region_match=region_match
    )
