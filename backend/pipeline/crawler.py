"""Multi-page website crawler and DOM/text extractor for Russian supplier sites."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
import trafilatura
from bs4 import BeautifulSoup

from backend.connectors.web_discovery import (
    DEFAULT_HEADERS,
    classify_http_exception,
    normalize_domain,
)

KEYWORD_BUCKETS: dict[str, tuple[str, ...]] = {
    "contacts": (
        "contact",
        "kontakt",
        "about",
        "o-kompanii",
        "контакты",
        "о компании",
    ),
    "terms": (
        "dostavk",
        "delivery",
        "oplat",
        "uslov",
        "opt",
        "horeca",
        "b2b",
        "доставка",
        "оплата",
        "опт",
        "условия",
    ),
    "prices_certs": (
        "price",
        "prays",
        "prajs",
        "sertifik",
        "kachestv",
        "прайс",
        "сертификат",
        "документ",
    ),
    "legal_requisites": (
        "rekvizit",
        "requisites",
        "privacy",
        "politic",
        "politika",
        "oferta",
        "dogovor",
        "реквизиты",
        "политика",
        "оферта",
    ),
}

SKIP_EXTENSIONS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".pdf",
    ".zip",
    ".rar",
    ".xlsx",
    ".xls",
    ".doc",
    ".docx",
    ".svg",
)

PHONE_RE = re.compile(
    r"(?:\+7|8|7)[\s\-\(]*\(?\d{3}\)?[\s\-]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}"
)
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
TG_MENTION_OR_LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/([A-Za-z0-9_]{4,})"
)
WA_LINK_RE = re.compile(r"(?:https?://)?(?:www\.)?wa\.me/(\d{7,15})")
INN_RE = re.compile(r"ИНН\s*[:№]?\s*\d{10,12}", re.IGNORECASE)
OGRN_RE = re.compile(r"ОГРН(?:ИП)?\s*[:№]?\s*\d{13,15}", re.IGNORECASE)

IGNORED_EMAIL_DOMAINS = {
    "example.com",
    "example.ru",
    "domain.com",
    "sentry.io",
    "wixpress.com",
}
IGNORED_EMAIL_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")
IGNORED_TG_HANDLES = {"share", "iv", "addstickers", "joinchat", "proxy", "s"}
BOT_PROTECTION_MARKERS = (
    "проверяем ваше соединение",
    "ddos-guard",
    "just a moment",
    "enable javascript and cookies",
    "вы не робот",
    "доступ ограничен",
    "service temporarily unavailable",
)

MAX_LLM_CONTEXT_CHARS = 18000
MAX_RAW_TEXT_CHARS = 120000


@dataclass(slots=True)
class CrawlResult:
    """Result of crawling a supplier landing page and procurement subpages."""

    landing_url: str
    final_url: str
    domain: str
    fetch_status: str
    error_detail: str | None = None
    subpages_crawled: int = 0
    subpage_urls: list[str] = field(default_factory=list)
    llm_context: str = ""
    full_raw_text: str = ""
    page_texts: dict[str, str] = field(default_factory=dict)
    dom_phones: list[str] = field(default_factory=list)
    dom_emails: list[str] = field(default_factory=list)
    dom_messengers: list[str] = field(default_factory=list)
    dom_inns: list[str] = field(default_factory=list)


def _normalize_extracted_messenger(raw_href: str) -> str | None:
    """Convert tg://, telegram.me, and api.whatsapp.com URLs into canonical https links."""
    href = (raw_href or "").strip()
    if not href:
        return None
    low = href.lower()
    if low.startswith("tg://resolve"):
        qs = parse_qs(urlparse(href).query)
        dom = (qs.get("domain") or [""])[0].strip().lstrip("@")
        if dom and dom.lower() not in IGNORED_TG_HANDLES:
            return f"https://t.me/{dom}"
        return None
    if "t.me/" in low or "telegram.me/" in low:
        m = TG_MENTION_OR_LINK_RE.search(href)
        if m:
            handle = m.group(1)
            if handle.lower() == "s":
                # Handle public channel preview links like t.me/s/channel
                tail = href.split("/s/", 1)[-1].split("?")[0].split("/")[0].strip()
                if tail and tail.lower() not in IGNORED_TG_HANDLES:
                    return f"https://t.me/{tail}"
                return None
            if handle.lower() not in IGNORED_TG_HANDLES:
                return f"https://t.me/{handle}"
        return None
    if "wa.me/" in low:
        m = WA_LINK_RE.search(href)
        if m:
            return f"https://wa.me/{m.group(1)}"
        return None
    if "whatsapp.com/" in low:
        qs = parse_qs(urlparse(href).query)
        raw_phone = (qs.get("phone") or [""])[0]
        digits = re.sub(r"\D", "", raw_phone)
        if len(digits) >= 7:
            return f"https://wa.me/{digits}"
        return None
    return None


def _filter_valid_emails(candidates: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in candidates:
        addr = raw.strip().strip(".,;:)>\"'").lower()
        if "@" not in addr:
            continue
        dom = addr.split("@", 1)[1]
        if "." not in dom or dom in IGNORED_EMAIL_DOMAINS:
            continue
        if any(addr.endswith(suf) for suf in IGNORED_EMAIL_SUFFIXES):
            continue
        if addr not in seen:
            seen.add(addr)
            result.append(addr)
    return result


def _extract_page_signals(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    mailto_links: list[str] = []
    tel_links: list[str] = []
    messenger_links: list[str] = []

    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"].strip()
        lower = href.lower()
        if lower.startswith("mailto:"):
            addr = href.split(":", 1)[1].split("?")[0].strip()
            if addr:
                mailto_links.append(addr)
        elif lower.startswith("tel:"):
            phone = href.split(":", 1)[1].strip()
            if phone:
                tel_links.append(phone)
        elif any(
            m in lower for m in ("t.me/", "telegram.me/", "tg://resolve", "wa.me/", "whatsapp.com/")
        ):
            normalized = _normalize_extracted_messenger(href)
            if normalized:
                messenger_links.append(normalized)

    footer_chunks: list[str] = []
    for footer in soup.find_all("footer"):
        txt = footer.get_text(" ", strip=True)
        if txt:
            footer_chunks.append(txt)
    footer_text = " | ".join(footer_chunks)[:2000]

    clean_soup = BeautifulSoup(html, "html.parser")
    for tag in clean_soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    visible_text = clean_soup.get_text(" ", strip=True)

    phones_regex = PHONE_RE.findall(visible_text)
    emails_regex = EMAIL_RE.findall(f"{visible_text}\n{footer_text}")
    for m in TG_MENTION_OR_LINK_RE.findall(visible_text):
        if m.lower() not in IGNORED_TG_HANDLES:
            messenger_links.append(f"https://t.me/{m}")
    for m in WA_LINK_RE.findall(visible_text):
        messenger_links.append(f"https://wa.me/{m}")

    inns = INN_RE.findall(visible_text)
    ogrns = OGRN_RE.findall(visible_text)

    main_text = trafilatura.extract(
        html,
        include_tables=True,
        include_links=False,
    )
    if not main_text:
        main_text = visible_text

    return {
        "main_text": main_text,
        "visible_text": visible_text,
        "mailto_links": _filter_valid_emails([*mailto_links, *emails_regex])[:10],
        "tel_links": list(dict.fromkeys(tel_links))[:10],
        "messenger_links": list(dict.fromkeys(messenger_links))[:10],
        "phones_regex": list(dict.fromkeys(p.strip() for p in phones_regex))[:10],
        "inns": list(dict.fromkeys(inns))[:5],
        "ogrns": list(dict.fromkeys(ogrns))[:5],
        "footer_text": footer_text,
        "soup": soup,
    }


def select_procurement_subpages(
    base_url: str,
    base_domain: str,
    soup: BeautifulSoup,
    limit: int = 4,
) -> list[str]:
    """Select up to `limit` subpages covering contacts, terms, prices/certs, and requisites."""
    bucket_candidates: dict[str, list[tuple[int, str]]] = {k: [] for k in KEYWORD_BUCKETS}
    seen_urls = {base_url.rstrip("/")}

    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        abs_url = urljoin(base_url, href).split("#")[0]
        parsed = urlparse(abs_url)
        if parsed.scheme not in ("http", "https"):
            continue
        if normalize_domain(abs_url) != base_domain:
            continue
        norm_key = abs_url.rstrip("/")
        if norm_key in seen_urls:
            continue
        if any(abs_url.lower().endswith(ext) for ext in SKIP_EXTENSIONS):
            continue

        anchor = a_tag.get_text(" ", strip=True).lower()
        haystack = f"{abs_url.lower()} {anchor}"
        for bucket, kws in KEYWORD_BUCKETS.items():
            hits = sum(1 for kw in kws if kw in haystack)
            if hits > 0:
                bucket_candidates[bucket].append((hits, abs_url))
                seen_urls.add(norm_key)
                break

    selected: list[str] = []
    for bucket in ("contacts", "terms", "prices_certs", "legal_requisites"):
        candidates = sorted(bucket_candidates[bucket], key=lambda x: -x[0])
        if candidates and len(selected) < limit:
            selected.append(candidates[0][1])

    if len(selected) < limit:
        remaining = [
            item
            for cands in bucket_candidates.values()
            for item in cands
            if item[1] not in selected
        ]
        for _, url in sorted(remaining, key=lambda x: -x[0]):
            if len(selected) >= limit:
                break
            selected.append(url)

    return selected


async def _fetch_single_page(client: httpx.AsyncClient, url: str) -> dict:
    try:
        resp = await client.get(url, follow_redirects=True)
    except Exception as exc:
        err_kind, err_detail = classify_http_exception(exc)
        return {
            "url": url,
            "final_url": url,
            "outcome": err_kind,
            "error_detail": err_detail,
            "html": "",
        }

    if resp.status_code >= 400:
        return {
            "url": url,
            "final_url": str(resp.url),
            "outcome": f"http_error_{resp.status_code}",
            "error_detail": f"HTTP {resp.status_code}",
            "html": "",
        }

    content_type = (resp.headers.get("content-type") or "").lower()
    if content_type and "html" not in content_type and "xml" not in content_type:
        return {
            "url": url,
            "final_url": str(resp.url),
            "outcome": "other_error",
            "error_detail": f"Non-HTML content-type: {content_type}",
            "html": "",
        }

    html = resp.text
    soup_check = BeautifulSoup(html, "html.parser")
    title_text = (soup_check.title.string or "").strip() if soup_check.title else ""
    for tag in soup_check(["script", "style", "noscript", "svg"]):
        tag.decompose()
    visible_str = soup_check.get_text(" ", strip=True)
    vis_len = len(visible_str)
    title_and_vis = f"{title_text} {visible_str[:600]}".lower()
    if vis_len < 1500 and any(marker in title_and_vis for marker in BOT_PROTECTION_MARKERS):
        return {
            "url": url,
            "final_url": str(resp.url),
            "outcome": "bot_protected",
            "error_detail": "Сайт закрыт антибот-проверкой",
            "html": "",
        }
    if len(html) > 2000 and vis_len < 250:
        return {
            "url": url,
            "final_url": str(resp.url),
            "outcome": "js_shell",
            "error_detail": "Страница загружается только через JavaScript",
            "html": html,
        }

    return {
        "url": url,
        "final_url": str(resp.url),
        "outcome": "ok",
        "error_detail": None,
        "html": html,
    }


async def crawl_supplier_site(
    http_client: httpx.AsyncClient,
    url: str,
    domain: str,
    max_subpages: int = 4,
    crawl_subpages: bool = True,
) -> CrawlResult:
    """Fetch landing page plus procurement subpages and assemble LLM/validation context."""
    landing = await _fetch_single_page(http_client, url)
    if landing["outcome"] != "ok":
        return CrawlResult(
            landing_url=url,
            final_url=landing["final_url"],
            domain=domain,
            fetch_status=landing["outcome"],
            error_detail=landing["error_detail"],
        )

    landing_signals = _extract_page_signals(landing["html"])
    pages: list[tuple[str, dict]] = [(landing["final_url"], landing_signals)]

    subpage_urls: list[str] = []
    if crawl_subpages and max_subpages > 0:
        final_domain = normalize_domain(landing["final_url"]) or domain
        subpage_urls = select_procurement_subpages(
            landing["final_url"],
            final_domain,
            landing_signals["soup"],
            limit=max_subpages,
        )
        sub_results = await asyncio.gather(
            *[_fetch_single_page(http_client, sub_u) for sub_u in subpage_urls]
        )
        for sub_res in sub_results:
            if sub_res["outcome"] == "ok":
                pages.append((sub_res["final_url"], _extract_page_signals(sub_res["html"])))

    all_mailto: list[str] = []
    all_tel: list[str] = []
    all_messengers: list[str] = []
    all_phones_regex: list[str] = []
    all_inns: list[str] = []
    all_ogrns: list[str] = []
    footers: list[str] = []
    sections: list[str] = []
    raw_chunks: list[str] = []
    page_texts: dict[str, str] = {}

    for page_url, sig in pages:
        all_mailto.extend(sig["mailto_links"])
        all_tel.extend(sig["tel_links"])
        all_messengers.extend(sig["messenger_links"])
        all_phones_regex.extend(sig["phones_regex"])
        all_inns.extend(sig["inns"])
        all_ogrns.extend(sig["ogrns"])
        if sig["footer_text"]:
            footers.append(f"[Footer {page_url}]: {sig['footer_text']}")
        sections.append(f"=== PAGE: {page_url} ===\n{sig['main_text']}")
        combined_page = f"{sig['main_text']}\n{sig['visible_text']}\n{sig['footer_text']}"
        page_texts[page_url] = combined_page
        raw_chunks.append(combined_page)

    dom_phones = list(dict.fromkeys([*all_tel, *all_phones_regex]))
    dom_emails = list(dict.fromkeys(all_mailto))
    dom_messengers = list(dict.fromkeys(all_messengers))
    dom_inns = list(dict.fromkeys(all_inns))

    meta_header = (
        f"TARGET SUPPLIER URL: {landing['final_url']}\n"
        f"DOM_MAILTO: {dom_emails}\n"
        f"DOM_TEL: {list(dict.fromkeys(all_tel))}\n"
        f"DOM_MESSENGERS: {dom_messengers}\n"
        f"REGEX_PHONES: {list(dict.fromkeys(all_phones_regex))}\n"
        f"REGEX_INN: {dom_inns}\n"
        f"REGEX_OGRN: {list(dict.fromkeys(all_ogrns))}\n"
        + "\n".join(dict.fromkeys(footers))[:2500]
        + "\n\n"
    )
    remaining = max(0, MAX_LLM_CONTEXT_CHARS - len(meta_header))
    llm_context = meta_header + "\n\n".join(sections)[:remaining]
    full_raw_text = (meta_header + "\n\n".join(raw_chunks))[:MAX_RAW_TEXT_CHARS]

    return CrawlResult(
        landing_url=url,
        final_url=landing["final_url"],
        domain=domain,
        fetch_status="ok",
        subpages_crawled=max(0, len(pages) - 1),
        subpage_urls=subpage_urls,
        llm_context=llm_context,
        full_raw_text=full_raw_text,
        page_texts=page_texts,
        dom_phones=dom_phones,
        dom_emails=dom_emails,
        dom_messengers=dom_messengers,
        dom_inns=dom_inns,
    )


def build_http_client(timeout: float = 15.0) -> httpx.AsyncClient:
    """Create shared configured httpx AsyncClient for crawling."""
    return httpx.AsyncClient(headers=DEFAULT_HEADERS, timeout=timeout)
