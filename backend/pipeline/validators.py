"""Deterministic code-enforced validators, normalizers, and deduplication."""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.pipeline.extractor import ExtractedSupplierRaw
from backend.schemas import EvidenceQuote, SupplierCard

PRICE_MARKER_KEYWORDS = (
    "прайс",
    "по запросу",
    "цены на сайте",
    "руб",
    "₽",
    "р/",
    "р.",
    "от ",
)

MESSENGER_PREFIXES = ("t.me/", "wa.me/", "api.whatsapp.com", "telegram.me/")


def validate_inn(inn: str | None) -> str | None:
    """Validate 10-digit or 12-digit Russian INN using official FNS checksum weights."""
    if not inn:
        return None
    digits = re.sub(r"\D", "", inn)
    if len(digits) not in (10, 12):
        return None
    if len(set(digits)) == 1:
        return None

    nums = [int(ch) for ch in digits]
    if len(nums) == 10:
        weights = (2, 4, 10, 3, 5, 9, 4, 6, 8)
        checksum = sum(w * d for w, d in zip(weights, nums[:9], strict=True)) % 11 % 10
        return digits if checksum == nums[9] else None

    w11 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    w12 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    c11 = sum(w * d for w, d in zip(w11, nums[:10], strict=True)) % 11 % 10
    c12 = sum(w * d for w, d in zip(w12, nums[:11], strict=True)) % 11 % 10
    return digits if (c11 == nums[10] and c12 == nums[11]) else None


def _normalize_text_for_match(text: str) -> str:
    lowered = text.lower().replace("ё", "е")
    cleaned = re.sub(r"[^\w\s₽%+]", " ", lowered)
    return re.sub(r"\s+", " ", cleaned).strip()


def verify_evidence_quote(quote: str, full_text: str) -> bool:
    """Verify quote exists in source text via normalized substring or token ratio."""
    norm_quote = _normalize_text_for_match(quote)
    if len(norm_quote) < 3 or not full_text:
        return False
    norm_text = _normalize_text_for_match(full_text)
    if norm_quote in norm_text:
        return True

    q_tokens = norm_quote.split()
    if len(q_tokens) < 3:
        return False
    t_tokens = norm_text.split()
    matched = 0
    pos = 0
    for qt in q_tokens:
        try:
            idx = t_tokens.index(qt, pos)
            matched += 1
            pos = idx + 1
        except ValueError:
            continue
    return (matched / len(q_tokens)) >= 0.75


def inn_appears_in_text(inn_digits: str, full_text: str) -> bool:
    """Ensure validated INN digits actually appear in crawled source text."""
    if not inn_digits or not full_text:
        return False
    pattern = r"[\s\-]*".join(inn_digits)
    return re.search(pattern, full_text) is not None


def clean_price_info(price_info: str | None) -> str | None:
    """Drop marketing fluff lacking numeric prices or explicit price-list markers."""
    if not price_info:
        return None
    cleaned = re.sub(r"\s+", " ", price_info).strip()
    if not cleaned:
        return None
    has_digit = any(ch.isdigit() for ch in cleaned)
    lower = cleaned.lower()
    has_marker = any(marker in lower for marker in PRICE_MARKER_KEYWORDS)
    if has_digit:
        return cleaned
    if "прайс" in lower or "по запросу" in lower or "цены на сайте" in lower:
        return cleaned
    if has_marker and ("₽" in cleaned or "руб" in lower):
        return cleaned
    return None


def _format_ru_phone(digits: str) -> str:
    if len(digits) == 10 and digits[0] in ("3", "4", "8", "9"):
        digits = ("8" if digits.startswith("800") else "7") + digits
    if len(digits) == 11 and digits[0] in ("7", "8"):
        body = digits[1:]
        if body.startswith("800"):
            return f"8 (800) {body[3:6]}-{body[6:8]}-{body[8:10]}"
        return f"+7 ({body[:3]}) {body[3:6]}-{body[6:8]}-{body[8:10]}"
    return digits


def normalize_phones(phones: list[str]) -> list[str]:
    """Normalize Russian phone numbers and deduplicate formatting variants."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in phones:
        digits = re.sub(r"\D", "", raw or "")
        if len(digits) < 7:
            continue
        formatted = _format_ru_phone(digits)
        if formatted not in seen:
            seen.add(formatted)
            result.append(formatted)
    return result


def normalize_emails(emails: list[str]) -> list[str]:
    """Normalize and deduplicate email addresses."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in emails:
        addr = (raw or "").strip().lower()
        if "@" not in addr or "." not in addr.split("@", 1)[1]:
            continue
        if addr not in seen:
            seen.add(addr)
            result.append(addr)
    return result


def normalize_messengers(messengers: list[str]) -> list[str]:
    """Normalize and deduplicate Telegram / WhatsApp handles and links."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in messengers:
        val = (raw or "").strip()
        if not val:
            continue
        lower = val.lower()
        if val.startswith("@"):
            val = f"https://t.me/{val[1:]}"
        elif any(lower.startswith(p) for p in MESSENGER_PREFIXES):
            val = f"https://{val}"
        key = val.rstrip("/").lower()
        if key not in seen:
            seen.add(key)
            result.append(val)
    return result


@dataclass(slots=True)
class CleanedExtraction:
    """Validated and normalized extraction fields ready for DaData and scoring."""

    company_name: str
    legal_name: str | None
    inn: str | None
    is_relevant_supplier: bool
    supplier_type: str
    city_or_regions: list[str]
    phones: list[str]
    emails: list[str]
    messengers: list[str]
    min_order: str | None
    price_info: str | None
    delivery_terms: str | None
    certificates_and_compliance: list[str]
    product_assortment_summary: str
    evidence_quotes: list[EvidenceQuote]


def validate_and_clean_extraction(
    raw: ExtractedSupplierRaw,
    full_source_text: str,
    base_url: str,
    domain: str,
    dom_phones: list[str] | None = None,
    dom_emails: list[str] | None = None,
    dom_messengers: list[str] | None = None,
) -> CleanedExtraction:
    """Enforce checksums, source-text grounding, phone/email normalization, and price filters."""
    verified_quotes: list[EvidenceQuote] = []
    for eq in raw.evidence_quotes:
        is_verified = verify_evidence_quote(eq.quote, full_source_text)
        verified_quotes.append(
            EvidenceQuote(
                field=eq.field,
                quote=eq.quote.strip(),
                source_url=eq.source_url or base_url,
                verified=is_verified,
            )
        )

    valid_inn = validate_inn(raw.inn)
    if valid_inn and not inn_appears_in_text(valid_inn, full_source_text):
        valid_inn = None

    phones = normalize_phones([*(raw.phones or []), *(dom_phones or [])])
    emails = normalize_emails([*(raw.emails or []), *(dom_emails or [])])
    messengers = normalize_messengers([*(raw.messengers or []), *(dom_messengers or [])])

    cleaned_price = clean_price_info(raw.price_info)
    company_name = (raw.company_name or "").strip() or domain

    certs = list(dict.fromkeys(c.strip() for c in raw.certificates_and_compliance if c.strip()))
    regions = list(dict.fromkeys(r.strip() for r in raw.city_or_regions if r.strip()))

    return CleanedExtraction(
        company_name=company_name,
        legal_name=(raw.legal_name or "").strip() or None,
        inn=valid_inn,
        is_relevant_supplier=raw.is_relevant_supplier,
        supplier_type=raw.supplier_type,
        city_or_regions=regions,
        phones=phones,
        emails=emails,
        messengers=messengers,
        min_order=(raw.min_order or "").strip() or None,
        price_info=cleaned_price,
        delivery_terms=(raw.delivery_terms or "").strip() or None,
        certificates_and_compliance=certs,
        product_assortment_summary=(raw.product_assortment_summary or "").strip(),
        evidence_quotes=verified_quotes,
    )


def _merge_card(primary: SupplierCard, duplicate: SupplierCard) -> SupplierCard:
    """Merge complementary fields from a duplicate card into the higher-scored primary card."""
    primary.phones = list(dict.fromkeys([*primary.phones, *duplicate.phones]))
    primary.emails = list(dict.fromkeys([*primary.emails, *duplicate.emails]))
    primary.messengers = list(dict.fromkeys([*primary.messengers, *duplicate.messengers]))
    primary.city_or_regions = list(
        dict.fromkeys([*primary.city_or_regions, *duplicate.city_or_regions])
    )
    primary.certificates_and_compliance = list(
        dict.fromkeys(
            [*primary.certificates_and_compliance, *duplicate.certificates_and_compliance]
        )
    )
    if not primary.inn and duplicate.inn:
        primary.inn = duplicate.inn
    if not primary.legal_name and duplicate.legal_name:
        primary.legal_name = duplicate.legal_name
    if not primary.min_order and duplicate.min_order:
        primary.min_order = duplicate.min_order
    if not primary.price_info and duplicate.price_info:
        primary.price_info = duplicate.price_info
    if not primary.delivery_terms and duplicate.delivery_terms:
        primary.delivery_terms = duplicate.delivery_terms
    if not primary.dadata and duplicate.dadata:
        primary.dadata = duplicate.dadata
    return primary


def deduplicate_cards(cards: list[SupplierCard]) -> list[SupplierCard]:
    """Deduplicate supplier cards by canonical domain, validated INN, or shared canonical phone."""
    ordered = sorted(cards, key=lambda c: c.score, reverse=True)
    kept: list[SupplierCard] = []
    by_domain: dict[str, int] = {}
    by_inn: dict[str, int] = {}
    by_phone: dict[str, int] = {}

    for card in ordered:
        match_idx: int | None = None
        if card.domain and card.domain in by_domain:
            match_idx = by_domain[card.domain]
        elif card.inn and card.inn in by_inn:
            match_idx = by_inn[card.inn]
        else:
            for ph in card.phones:
                if ph in by_phone:
                    match_idx = by_phone[ph]
                    break

        if match_idx is not None:
            kept[match_idx] = _merge_card(kept[match_idx], card)
            continue

        idx = len(kept)
        kept.append(card)
        if card.domain:
            by_domain[card.domain] = idx
        if card.inn:
            by_inn[card.inn] = idx
        for ph in card.phones:
            by_phone[ph] = idx

    return kept
