"""Deterministic code-enforced validators, normalizers, and deduplication."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from backend.pipeline.extractor import ExtractedSupplierRaw
from backend.pipeline.region_filter import clean_city_or_regions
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
IGNORED_TG_HANDLES = {"share", "iv", "addstickers", "joinchat", "proxy", "s"}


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
        cleaned = re.sub(r"[\u200b-\u200f\ufeff\s]+", "", raw or "").lower()
        addr = cleaned.strip(".,;:<>\"'")
        if "@" not in addr or "." not in addr.split("@", 1)[1]:
            continue
        if addr not in seen:
            seen.add(addr)
            result.append(addr)
    return result


def _normalize_single_messenger(raw: str) -> str | None:
    val = (raw or "").strip()
    if not val:
        return None
    low = val.lower()
    if low.startswith("tg://resolve"):
        qs = parse_qs(urlparse(val).query)
        dom = (qs.get("domain") or [""])[0].strip().lstrip("@")
        if dom and dom.lower() not in IGNORED_TG_HANDLES:
            return f"https://t.me/{dom}"
        return None
    if val.startswith("@"):
        handle = val[1:].split("?")[0].split("/")[0].strip()
        if handle and handle.lower() not in IGNORED_TG_HANDLES:
            return f"https://t.me/{handle}"
        return None
    if any(low.startswith(p) for p in MESSENGER_PREFIXES):
        val = f"https://{val}"
        low = val.lower()
    if "telegram.me/" in low or "t.me/" in low:
        m = re.search(r"(?:t\.me|telegram\.me)/(?:s/)?([A-Za-z0-9_]{4,})", val, re.IGNORECASE)
        if not m:
            return None
        handle = m.group(1)
        if handle.lower() in IGNORED_TG_HANDLES:
            return None
        return f"https://t.me/{handle}"
    if "whatsapp.com/" in low:
        qs = parse_qs(urlparse(val).query)
        digits = re.sub(r"\D", "", (qs.get("phone") or [""])[0])
        if len(digits) >= 7:
            return f"https://wa.me/{digits}"
        return None
    if "wa.me/" in low:
        m = re.search(r"wa\.me/(\d{7,15})", val, re.IGNORECASE)
        if m:
            return f"https://wa.me/{m.group(1)}"
        return None
    return None


def normalize_messengers(messengers: list[str]) -> list[str]:
    """Normalize and deduplicate Telegram / WhatsApp handles and links."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in messengers:
        val = _normalize_single_messenger(raw)
        if not val:
            continue
        key = val.rstrip("/").lower()
        if key not in seen:
            seen.add(key)
            result.append(val)
    return result


def _is_phone_grounded(norm_phone: str, dom_norm_set: set[str], text_digits: str) -> bool:
    if norm_phone in dom_norm_set:
        return True
    digits = re.sub(r"\D", "", norm_phone)
    if len(digits) == 11 and digits[0] in ("7", "8"):
        return digits[1:] in text_digits
    if len(digits) >= 7:
        return digits in text_digits
    return False


def _is_messenger_grounded(
    norm_url: str,
    dom_norm_set: set[str],
    full_text_lower: str,
    text_digits: str,
) -> bool:
    key = norm_url.rstrip("/").lower()
    if key in dom_norm_set:
        return True
    if "t.me/" in key:
        handle = key.split("t.me/", 1)[1].split("?", 1)[0].split("/", 1)[0]
        if not handle:
            return False
        return (
            f"t.me/{handle}" in full_text_lower
            or f"telegram.me/{handle}" in full_text_lower
            or f"@{handle}" in full_text_lower
            or f"domain={handle}" in full_text_lower
        )
    if "wa.me/" in key:
        wa_digits = re.sub(r"\D", "", key.split("wa.me/", 1)[1])
        if len(wa_digits) == 11 and wa_digits[0] in ("7", "8"):
            return wa_digits[1:] in text_digits
        return len(wa_digits) >= 7 and wa_digits in text_digits
    return False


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

    verified_dom_phones = normalize_phones(dom_phones or [])
    verified_dom_emails = normalize_emails(dom_emails or [])
    verified_dom_messengers = normalize_messengers(dom_messengers or [])

    dom_phone_set = set(verified_dom_phones)
    dom_email_set = set(verified_dom_emails)
    dom_messenger_set = {m.rstrip("/").lower() for m in verified_dom_messengers}

    text_digits = re.sub(r"\D", "", full_source_text or "")
    text_lower = (full_source_text or "").lower()

    grounded_llm_phones = [
        p
        for p in normalize_phones(raw.phones or [])
        if _is_phone_grounded(p, dom_phone_set, text_digits)
    ]
    grounded_llm_emails = [
        e
        for e in normalize_emails(raw.emails or [])
        if e in dom_email_set or (text_lower and e in text_lower)
    ]
    grounded_llm_messengers = [
        m
        for m in normalize_messengers(raw.messengers or [])
        if _is_messenger_grounded(m, dom_messenger_set, text_lower, text_digits)
    ]

    phones = list(dict.fromkeys([*grounded_llm_phones, *verified_dom_phones]))
    emails = list(dict.fromkeys([*grounded_llm_emails, *verified_dom_emails]))
    messengers = list(dict.fromkeys([*grounded_llm_messengers, *verified_dom_messengers]))

    cleaned_price = clean_price_info(raw.price_info)
    company_name = (raw.company_name or "").strip() or domain

    certs = list(dict.fromkeys(c.strip() for c in raw.certificates_and_compliance if c.strip()))
    regions = clean_city_or_regions(raw.city_or_regions)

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
    seen_tg = {tc.handle.lower() for tc in primary.telegram_contacts}
    for tc in duplicate.telegram_contacts:
        if tc.handle.lower() not in seen_tg:
            seen_tg.add(tc.handle.lower())
            primary.telegram_contacts.append(tc)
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
    if primary.rating is None and duplicate.rating is not None:
        primary.rating = duplicate.rating
        primary.reviews_count = duplicate.reviews_count
    elif (
        duplicate.rating is not None
        and primary.reviews_count is None
        and duplicate.reviews_count is not None
    ):
        primary.reviews_count = duplicate.reviews_count
    if not primary.address and duplicate.address:
        primary.address = duplicate.address
    if not primary.maps_url and duplicate.maps_url:
        primary.maps_url = duplicate.maps_url
    return primary


_RU_ADDRESS_TOKENS: tuple[tuple[str, str], ...] = (
    ("Sverdlovsk Oblast", "Свердловская обл."),
    ("Moscow Oblast", "Московская обл."),
    ("Leningrad Oblast", "Ленинградская обл."),
    ("Republic of Tatarstan", "Респ. Татарстан"),
    ("Krasnodar Krai", "Краснодарский край"),
    ("Novosibirsk Oblast", "Новосибирская обл."),
    ("Nizhny Novgorod Oblast", "Нижегородская обл."),
    ("Chelyabinsk Oblast", "Челябинская обл."),
    ("Samara Oblast", "Самарская обл."),
    ("Rostov Oblast", "Ростовская обл."),
    ("Voronezh Oblast", "Воронежская обл."),
    ("Saint Petersburg", "Санкт-Петербург"),
    ("Saint-Petersburg", "Санкт-Петербург"),
    ("Nizhny Novgorod", "Нижний Новгород"),
    ("Rostov-on-Don", "Ростов-на-Дону"),
    ("St Petersburg", "Санкт-Петербург"),
    ("Yekaterinburg", "Екатеринбург"),
    ("Ekaterinburg", "Екатеринбург"),
    ("Novosibirsk", "Новосибирск"),
    ("Chelyabinsk", "Челябинск"),
    ("Krasnodar", "Краснодар"),
    ("Tatarstan", "Татарстан"),
    ("Volgograd", "Волгоград"),
    ("Voronezh", "Воронеж"),
    ("Moscow", "Москва"),
    ("Russia", "Россия"),
    ("Samara", "Самара"),
    ("Kazan", "Казань"),
    ("Perm", "Пермь"),
    ("Ufa", "Уфа"),
    ("Oblast", "обл."),
    ("Krai", "край"),
    ("Naberezhnaya", "наб."),
    ("Ploshchad", "пл."),
    ("Pereulok", "пер."),
    ("Building", "стр."),
    ("Prospekt", "пр-т"),
    ("Prospect", "пр-т"),
    ("Proyezd", "проезд"),
    ("Proezd", "проезд"),
    ("Bulvar", "б-р"),
    ("Shosse", "шоссе"),
    ("Ulitsa", "ул."),
    ("Street", "ул."),
    ("Korpus", "корп."),
    ("Office", "офис"),
    ("Trakt", "тракт"),
    ("Bldg", "стр."),
    ("Ave", "пр-т"),
    ("St", "ул."),
)

_LATIN_DIGRAPHS: tuple[tuple[str, str], ...] = (
    ("shch", "щ"),
    ("oye", "ое"),
    ("aye", "ае"),
    ("eye", "ее"),
    ("zh", "ж"),
    ("ch", "ч"),
    ("sh", "ш"),
    ("kh", "х"),
    ("ts", "ц"),
    ("yu", "ю"),
    ("ya", "я"),
    ("yo", "ё"),
    ("ye", "е"),
    ("oy", "ой"),
    ("ay", "ай"),
    ("ey", "ей"),
    ("iy", "ий"),
    ("yy", "ый"),
)

_LATIN_SINGLE: dict[str, str] = {
    "a": "а",
    "b": "б",
    "c": "к",
    "d": "д",
    "e": "е",
    "f": "ф",
    "g": "г",
    "h": "х",
    "i": "и",
    "j": "й",
    "k": "к",
    "l": "л",
    "m": "м",
    "n": "н",
    "o": "о",
    "p": "п",
    "q": "к",
    "r": "р",
    "s": "с",
    "t": "т",
    "u": "у",
    "v": "в",
    "w": "в",
    "x": "кс",
    "y": "ы",
    "z": "з",
}


def _translit_latin_word(match: re.Match[str]) -> str:
    word = match.group(0)
    out: list[str] = []
    i = 0
    low = word.lower()
    while i < len(word):
        matched = False
        for dig, cyr in _LATIN_DIGRAPHS:
            if low.startswith(dig, i):
                out.append(cyr.capitalize() if word[i].isupper() else cyr)
                i += len(dig)
                matched = True
                break
        if matched:
            continue
        ch_cyr = _LATIN_SINGLE.get(low[i], low[i])
        out.append(ch_cyr.upper() if word[i].isupper() else ch_cyr)
        i += 1
    return "".join(out)


def localize_ru_address(address: str | None) -> str | None:
    """Convert English/transliterated Russian Maps addresses into clean Cyrillic."""
    if not address or not address.strip():
        return address
    cleaned = address.strip()
    if not re.search(r"[A-Za-z]", cleaned):
        return cleaned

    for en_tok, ru_tok in _RU_ADDRESS_TOKENS:
        cleaned = re.sub(rf"\b{re.escape(en_tok)}\b\.?", ru_tok, cleaned, flags=re.IGNORECASE)

    cleaned = re.sub(r"(?<=\d)c(?=\d)", "с", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?<=\d)k(?=\d)", "к", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[A-Za-z]+", _translit_latin_word, cleaned)
    cleaned = re.sub(r"\.\.+", ".", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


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
