"""Deterministic region matching, nationwide delivery detection, and Ukraine exclusion."""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlparse

NON_GEO_PLACEHOLDERS = {
    "-",
    "—",
    "n/a",
    "none",
    "null",
    "не указан",
    "не указана",
    "не указано",
    "неизвестно",
    "нет данных",
    "не определено",
}

# Unambiguous region/abbreviation aliases for major Russian cities.
# Keep all entries lowercase with 'ё' normalized to 'е'; avoid tiny 2-letter tokens
# that can collide with common Russian words (e.g. "мо", "рт").
CITY_REGION_ALIASES: dict[str, tuple[str, ...]] = {
    "москва": (
        "москв",
        "московск",
        "подмосков",
        "зеленоград",
        "химки",
        "мытищи",
        "люберц",
        "подольск",
        "балаших",
        "одинцов",
        "красногорск",
        "котельник",
        "видное",
        "фуд сити",
        "food city",
    ),
    "санкт-петербург": ("санкт-петербург", "петербург", "спб", "ленинградск", "ленобласт", "питер"),
    "екатеринбург": ("екатеринбург", "екб", "свердловск"),
    "казань": ("казан", "татарстан"),
    "новосибирск": ("новосибирск", "нсо"),
    "нижний новгород": ("нижний новгород", "нижегородск", "н.новгород", "н. новгород"),
    "челябинск": ("челябинск", "южный урал"),
    "самара": ("самар",),
    "омск": ("омск",),
    "ростов-на-дону": ("ростов-на-дон", "ростов на дону", "ростовск"),
    "уфа": ("уфимск", "башкортостан", "башкир"),
    "красноярск": ("красноярск",),
    "пермь": ("перм",),
    "воронеж": ("воронеж",),
    "волгоград": ("волгоград",),
    "краснодар": ("краснодар", "кубан"),
    "саратов": ("саратов",),
    "тюмень": ("тюмен",),
    "тольятти": ("тольятти", "самарск"),
    "ижевск": ("ижевск", "удмурт"),
    "барнаул": ("барнаул", "алтайск"),
    "ульяновск": ("ульяновск",),
    "иркутск": ("иркутск",),
    "хабаровск": ("хабаровск",),
    "владивосток": ("владивосток", "приморск"),
    "ярославль": ("ярослав",),
    "махачкала": ("махачкал", "дагестан"),
    "томск": ("томск",),
    "оренбург": ("оренбург",),
    "кемерово": ("кемеров", "кузбасс"),
    "новокузнецк": ("новокузнецк", "кузбасс", "кемеров"),
    "рязань": ("рязан",),
    "астрахань": ("астрахан",),
    "набережные челны": ("набережные челны", "наб. челны", "челн", "татарстан"),
    "пенза": ("пенз",),
    "липецк": ("липецк",),
    "киров": ("кировск",),
    "чебоксары": ("чебоксар", "чуваш"),
    "калининград": ("калининград",),
    "тула": ("тульск",),
    "курск": ("курск",),
    "ставрополь": ("ставропол",),
    "улан-удэ": ("улан-удэ", "улан удэ", "бурят"),
    "тверь": ("твер",),
    "магнитогорск": ("магнитогорск", "челябинск"),
    "брянск": ("брянск",),
    "иваново": ("ивановск", "иваново"),
    "белгород": ("белгород",),
    "сочи": ("сочи", "адлер"),
    "сургут": ("сургут", "хмао", "югр"),
    "владимир": ("владимирск",),
    "чита": ("забайкальск",),
    "архангельск": ("архангельск",),
    "калуга": ("калужск", "калуг"),
    "смоленск": ("смоленск",),
    "вологда": ("вологод", "вологд"),
    "саранск": ("саранск", "мордов"),
    "якутск": ("якут", "саха"),
    "грозный": ("грозн", "чечен", "чечн"),
    "череповец": ("черепов", "вологод"),
    "орел": ("орловск",),
    "владикавказ": ("владикавказ", "осети"),
    "мурманск": ("мурманск",),
    "тамбов": ("тамбов",),
    "петрозаводск": ("петрозаводск", "карели"),
    "нижневартовск": ("нижневартовск", "хмао", "югр"),
    "кострома": ("костром",),
    "новороссийск": ("новороссийск", "краснодарск"),
    "йошкар-ола": ("йошкар-ол", "йошкар ол", "марий эл"),
    "симферополь": ("симферопол", "крым"),
    "севастополь": ("севастопол", "крым"),
    "благовещенск": ("благовещенск", "амурск"),
    "сыктывкар": ("сыктывкар", "коми"),
    "нальчик": ("нальчик", "кабардино"),
    "южно-сахалинск": ("южно-сахалинск", "сахалин"),
    "петропавловск-камчатский": ("петропавловск-камчатск", "камчат"),
    "абакан": ("абакан", "хакаси"),
}

# Short city names that need word-boundary regexes so they don't match unrelated words.
SHORT_CITY_WORD_REGEXES: dict[str, re.Pattern[str]] = {
    "уфа": re.compile(r"\bуф[аеуыо]й?\b"),
    "чита": re.compile(r"\bчит[аеуыо]й?\b"),
    "тула": re.compile(r"\bтул[аеуыо]й?\b"),
    "орел": re.compile(r"\b(?:орел|орл[аеу])\b"),
    "киров": re.compile(r"\bкиров[аеу]?\b"),
    "владимир": re.compile(r"\b(?:г\.?\s*владимир|владимире)\b"),
}

NATIONWIDE_DELIVERY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bпо\s+(?:всей\s+)?(?:россии|рф)\b"),
    re.compile(r"\bвся\s+(?:россия|рф)\b"),
    re.compile(r"\bдоставка\s+(?:по\s+)?(?:рф|россии)\b"),
    re.compile(r"\b(?:в|по)\s+(?:любые\s+|все\s+)?регион(?:ы|ам|ов|ах)\b"),
    re.compile(r"\bотправка\s+(?:в|по)\s+(?:регион|рф|росси)"),
    re.compile(r"\bмежгород\w*\b"),
    re.compile(r"\bтранспортн(?:ой|ыми)\s+компан"),
    re.compile(r"\b(?:доставка|отправка|отгрузка)\s+тк\b"),
    re.compile(r"\bчерез\s+тк\b"),
    re.compile(r"\b(?:деловые\s+линии|пэк|сдэк|байкал-сервис|желдорэкспедиция|тк\s+кит)\b"),
)

# Substrings safe for SQL `NOT (... LIKE ANY(...))` pre-filtering on Sensor Postgres view.
SQL_UKRAINE_EXCLUSION_PATTERNS: tuple[str, ...] = (
    "%+380%",
    "%₴%",
    "%🇺🇦%",
    "%украин%",
    "%україн%",
    "%єдрпоу%",
    "%егрпоу%",
    "%нова пошта%",
    "%новая почта%",
    "%приватбанк%",
    "%монобанк%",
    "%prom.ua%",
    "%olx.ua%",
)

SQL_NOISE_EXCLUSION_PATTERNS: tuple[str, ...] = (
    "%ваканси%",
    "%резюме%",
    "%ищу работу%",
    "%подработк%",
    "%грузчик%",
    "%требуется повар%",
    "%требуется официант%",
    "%помощник на склад%",
    "%скупаем%",
    "%ищу поставщика%",
    "%ищем поставщика%",
    "%парфюмери%",
    "%триммер%",
    "%для ногтей%",
    "%автоароматиз%",
    "%портативные электростанц%",
    "%hi-fi акустик%",
    "%эхолот%",
    "%кредит для бизнеса%",
    "%перепродажа ai%",
)

SENSOR_NOISE_RE = re.compile(
    r"(?:"
    r"\bваканси\w*|\bрезюме\b|\bищу\s+работу\b|\bподработк\w*|\bгрузчик\w*|"
    r"\bпомощник\w*\s+на\s+склад\b|\bтребуется\s+(?:повар|официант|курьер|сотрудник)\b|"
    r"\bстрого\s+анонимно\b|\bвыплата\s+каждый\s+день\b|"
    r"\bкуплю\b|\bскупаем\b|\bищ(?:у|ем)\s+(?:поставщика|производство)\b|"
    r"\bпарфюмери\w*|\bтриммер\w*|\bдля\s+ногтей\b|\bавтоароматиз\w*|"
    r"\bэлектростанц\w*|\bhi-?fi\s+акустик\w*|\bэхолот\w*|"
    r"\bперепродажа\s+ai|\bкредит(?:овани[ея]|\s+для\s+бизнеса)\b|"
    r"\bвебинар\w*|\bмарафон\w*|\bказино\b"
    r")"
)

SQL_NATIONWIDE_PATTERNS: tuple[str, ...] = (
    "%по рф%",
    "%по всей рф%",
    "%по россии%",
    "%по всей россии%",
    "%вся рф%",
    "%вся россия%",
    "%в регионы%",
    "%по регионам%",
    "%транспортной компанией%",
    "%отправка тк%",
    "%доставка тк%",
)

UA_HOST_RE = re.compile(r"(?:^|\.)ua$", re.IGNORECASE)
UA_TEXT_URL_RE = re.compile(
    r"(?:https?://|@|[a-z0-9\-]+\.)[a-z0-9\-\.]+\.ua(?:/|\b)",
    re.IGNORECASE,
)
UA_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?380[\s\-\(\)]*\d{2}[\s\-\(\)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}"
    r"|wa\.me/380\d{7,12}|phone=380\d{7,12}"
    r"|0(?:50|63|66|67|68|73|93|95|96|97|98|99)[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2})(?!\d)",
    re.IGNORECASE,
)
UA_LETTERS_RE = re.compile(r"[іїєґ]")
UA_MARKERS_RE = re.compile(
    r"(?:"
    r"🇺🇦|\bукраин[аеуыой]\b|\bукраїн[аеиіою]\b|\bukraine\b|"
    r"\bгрн\.?\b|\bгрив(?:ен|на|ны|ень|ні|ню)\b|₴|\buah\b|"
    r"\bєдрпоу\b|\bегрпоу\b|\bфоп\b|\bфлп\b|\bтов\b|\bпрат\b|\bтзов\b|"
    r"нова\s+пошта|новая\s+почта|укрпошта|приватбанк|privat24|монобанк|monobank|"
    r"\bкиев(?:а|у|е|ом)?\b|\bкиевск\w*\s+обл\w*\b|\bкиїв\w*\b|\bkyiv\b|\bkiev\b|"
    r"\bхарьков(?:а|у|е|ом)?\b|\bхарьковск\w*\s+обл\w*\b|\bхарків\w*\b|\bkharkiv\b|\bkharkov\b|"
    r"\bодесс(?:а|е|у|ы|ой)?\b|\bодесск\w*\s+обл\w*\b|\bодес(?:а|і|у|и|ьк\w*)\b|"
    r"\bodessa\b|\bodesa\b|"
    r"\bднепропетровск\w*\b|\bдніпро\w*\b|\bднепр\b|\bdnipro\b|"
    r"\b(?:г\.?\s*|м\.?\s*|по\s+|в\s+|из\s+|склад\s+в\s+)львов[аеу]?\b|"
    r"\bльвовск\w*\s+обл\w*\b|\bльвів\w*\b|\blviv\b|"
    r"\bзапорожь[еяю]\b|\bзапорожск\w*\s+обл\w*\b|\bзапоріж\w*\b|"
    r"\bвинниц[аеуы]\b|\bвинницк\w*\s+обл\w*\b|\bвінниц\w*\b|"
    r"\bполтав(?:а|е|у|ы|ой)\b|\bполтавск\w*\s+обл\w*\b|"
    r"\bчернигов(?:а|у|е|ом)?\b|\bчерниговск\w*\s+обл\w*\b|\bчернігів\w*\b|"
    r"\bчеркасс(?:ах|ы|ам)?\b|\bчеркасск\w*\s+обл\w*\b|\bчеркас\w*\b|"
    r"\bжитомир\w*\b|"
    r"\b(?:г\.?\s*|м\.?\s*|в\s+|по\s+|из\s+)сум(?:ах|ы|и)\b|\bсумск\w*\s+обл\w*\b|"
    r"\bхмельницк\w*\b|\bхмельницьк\w*\b|"
    r"\bчерновц\w*\b|\bчернівц\w*\b|"
    r"\bровенск\w*\b|\bрівнен\w*\b|\b(?:г\.?\s*|м\.?\s*|в\s+|по\s+)ровно\b|\bрівне\b|"
    r"\bивано-?франковск\w*\b|\bівано-?франківськ\w*\b|"
    r"\bтернопол\w*\b|\bтернопіль\w*\b|"
    r"\bлуцк(?:а|у|е|ом)?\b|\bлуцьк\w*\b|\bволынск\w*\b|"
    r"\bужгород\w*\b|\bзакарпат\w*\b|"
    r"\bкропивницк\w*\b|\bкропивницьк\w*\b|\bкировоград\w*\b|\bкіровоград\w*\b|"
    r"\bкрив(?:ой|ом|ого)\s+рог\w*\b|\bкрив\w*\s+ріг\b|"
    r"\bкременчуг\w*\b|\bкременчук\w*\b|"
    r"\bбел(?:ая|ой|ую)\s+церков\w*\b|\bбіл\w*\s+церкв\w*\b|"
    r"\bмиколаїв\w*\b|\bниколаевск\w*\s+обл\w*\b|\b(?:г\.?\s*|м\.?\s*)николаев\b"
    r")"
)
UA_STRICT_CITY_LIST_RE = re.compile(
    r"\b(?:львов|днепр|сумы|суми|ровно|николаев|мукачево|бердичев|умань|мелитополь|"
    r"херсон|бровары|ирпень|борисполь|одесса|киев|харьков|полтава|чернигов|черкассы|"
    r"житомир|винница|хмельницкий|черновцы|тернополь|луцк|ужгород|кропивницкий)\b"
)


def normalize_ru(text: str) -> str:
    """Lowercase text with 'ё' normalized to 'е'."""
    return (text or "").strip().lower().replace("ё", "е")


def clean_city_or_regions(regions: Iterable[str]) -> list[str]:
    """Deduplicate region names and drop non-geographic placeholder strings."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in regions:
        val = (raw or "").strip()
        if not val:
            continue
        low = normalize_ru(val)
        if low in NON_GEO_PLACEHOLDERS:
            continue
        if low not in seen:
            seen.add(low)
            cleaned.append(val)
    return cleaned


def city_stem(city: str) -> str:
    """Compute a Russian city root stem for case-insensitive inflection matching."""
    cleaned = normalize_ru(city)
    if len(cleaned) >= 5 and cleaned[-1] in "аяьи":
        return cleaned[:-1]
    return cleaned


def city_match_tokens(target_city: str) -> list[str]:
    """Return lowercase city stem plus regional/oblast aliases for a Russian target city."""
    norm = normalize_ru(target_city)
    if not norm:
        return []
    tokens: list[str] = []
    aliases = CITY_REGION_ALIASES.get(norm, ())
    if norm not in SHORT_CITY_WORD_REGEXES:
        stem = city_stem(norm)
        if stem:
            tokens.append(stem)
    for alias in aliases:
        if alias not in tokens:
            tokens.append(alias)
    return tokens


def sql_city_patterns(target_city: str) -> list[str]:
    """Return SQL `LIKE` patterns (`%token%`) prioritizing local city/region matches."""
    norm = normalize_ru(target_city)
    if not norm:
        return []
    tokens = city_match_tokens(target_city)
    if norm in SHORT_CITY_WORD_REGEXES and norm not in tokens:
        tokens.append(norm)
    return [f"%{tok}%" for tok in tokens if len(tok) >= 3]


def text_matches_city(text: str, target_city: str) -> bool:
    """Return True if text confirms presence or delivery in `target_city` or its region."""
    norm_city = normalize_ru(target_city)
    norm_text = normalize_ru(text)
    if not norm_city or not norm_text:
        return False

    short_re = SHORT_CITY_WORD_REGEXES.get(norm_city)
    if short_re and short_re.search(norm_text):
        return True

    for tok in city_match_tokens(target_city):
        if len(tok) <= 3:
            if re.search(rf"\b{re.escape(tok)}\b", norm_text):
                return True
        elif tok in norm_text:
            return True
    return False


def has_nationwide_ru_delivery(
    text: str,
    city_or_regions: Iterable[str] = (),
) -> bool:
    """Return True when text or region tags indicate Russia-wide delivery."""
    norm_text = normalize_ru(text)
    if any(pat.search(norm_text) for pat in NATIONWIDE_DELIVERY_PATTERNS):
        return True
    for reg in city_or_regions:
        norm_reg = normalize_ru(reg)
        if norm_reg in {"рф", "россия", "вся рф", "вся россия", "по рф", "по россии", "регионы рф"}:
            return True
        if any(pat.search(norm_reg) for pat in NATIONWIDE_DELIVERY_PATTERNS):
            return True
    return False


def is_ukrainian_domain(domain_or_url: str | None) -> bool:
    """Return True if domain, URL, or email host belongs to the `.ua` TLD."""
    raw = (domain_or_url or "").strip().lower()
    if not raw:
        return False
    if "@" in raw and "://" not in raw:
        host = raw.rsplit("@", 1)[1].split("/", 1)[0].split(":", 1)[0]
    elif "://" in raw:
        host = (urlparse(raw).hostname or "").lower()
    else:
        host = raw.split("/", 1)[0].split(":", 1)[0]
    host = host.strip(".")
    return bool(host and UA_HOST_RE.search(host))


def is_ukrainian_phone(phone_or_messenger: str | None) -> bool:
    """Return True if a phone number or WhatsApp link uses Ukraine's +380 code."""
    raw = (phone_or_messenger or "").strip()
    if not raw:
        return False
    if UA_PHONE_RE.search(raw):
        return True
    digits = re.sub(r"\D", "", raw)
    return len(digits) == 12 and digits.startswith("380")


def is_ukrainian_text(text: str | None, *, strict_city_list: bool = False) -> bool:
    """Return True if free text or region labels contain unmistakable Ukrainian markers."""
    norm = normalize_ru(text or "")
    if not norm:
        return False
    if UA_LETTERS_RE.search(norm):
        return True
    if UA_PHONE_RE.search(norm):
        return True
    if UA_TEXT_URL_RE.search(norm):
        return True
    if UA_MARKERS_RE.search(norm):
        return True
    return bool(strict_city_list and UA_STRICT_CITY_LIST_RE.search(norm))


def is_ukrainian_supplier(
    *,
    domain: str | None = None,
    source_url: str | None = None,
    company_name: str | None = None,
    legal_name: str | None = None,
    city_or_regions: Iterable[str] = (),
    address: str | None = None,
    delivery_terms: str | None = None,
    price_info: str | None = None,
    phones: Iterable[str] = (),
    emails: Iterable[str] = (),
    messengers: Iterable[str] = (),
    product_assortment_summary: str | None = None,
    extra_texts: Iterable[str] = (),
) -> bool:
    """Detect Ukrainian suppliers across domains, contacts, regions, and extracted fields."""
    if is_ukrainian_domain(domain) or is_ukrainian_domain(source_url):
        return True
    if any(is_ukrainian_domain(em) for em in emails):
        return True
    if any(is_ukrainian_phone(ph) for ph in phones):
        return True
    if any(is_ukrainian_phone(ms) for ms in messengers):
        return True
    for reg in city_or_regions:
        if is_ukrainian_text(reg, strict_city_list=True):
            return True
    for text_val in (
        company_name,
        legal_name,
        address,
        delivery_terms,
        price_info,
        product_assortment_summary,
        *extra_texts,
    ):
        if is_ukrainian_text(text_val):
            return True
    return False


def is_sensor_noise_text(text: str | None) -> bool:
    """Return True if a Sensor message is clearly a vacancy, buyer ad, or non-HoReCa spam."""
    norm = normalize_ru(text or "")
    if not norm:
        return False
    return bool(SENSOR_NOISE_RE.search(norm))
