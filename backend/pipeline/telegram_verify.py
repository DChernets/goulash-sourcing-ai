"""Verify Telegram handles via public t.me preview cards to distinguish person vs channel/bot."""

from __future__ import annotations

import asyncio
import re

import httpx
from bs4 import BeautifulSoup

from backend.schemas import TelegramEntityKind, VerifiedTelegramContact

TME_HANDLE_RE = re.compile(r"https?://(?:www\.)?(?:t\.me|telegram\.me)/([A-Za-z0-9_]{4,})", re.I)


def extract_tme_handle(url: str) -> str | None:
    """Extract Telegram username from a canonical t.me URL."""
    m = TME_HANDLE_RE.search(url or "")
    return m.group(1) if m else None


def parse_tme_preview_html(html: str, handle: str) -> VerifiedTelegramContact | None:
    """Classify a Telegram handle from its public t.me HTML preview page.

    Returns None when the handle does not exist (both title and extra metadata missing).
    """
    soup = BeautifulSoup(html, "html.parser")
    title_el = soup.select_one(".tgme_page_title")
    extra_el = soup.select_one(".tgme_page_extra")
    action_el = soup.select_one(".tgme_action_button_new")
    preview_el = soup.select_one(".tgme_page_context_link")

    title = title_el.get_text(" ", strip=True) if title_el else None
    extra = extra_el.get_text(" ", strip=True) if extra_el else None
    action = action_el.get_text(" ", strip=True) if action_el else ""
    preview = preview_el.get_text(" ", strip=True) if preview_el else ""

    if not title and not extra:
        return None

    extra_low = (extra or "").lower()
    action_low = action.lower()
    preview_low = preview.lower()

    kind: TelegramEntityKind = "unknown"
    can_dm = False

    if "subscriber" in extra_low or "подписчик" in extra_low or "preview channel" in preview_low:
        kind = "channel"
        can_dm = False
    elif "member" in extra_low or "участник" in extra_low:
        kind = "group"
        can_dm = False
    elif "start bot" in action_low or handle.lower().endswith("bot"):
        kind = "bot"
        can_dm = True
    elif "send message" in action_low:
        kind = "person"
        can_dm = True

    return VerifiedTelegramContact(
        url=f"https://t.me/{handle}",
        handle=handle,
        kind=kind,
        title=title or None,
        can_dm=can_dm,
    )


async def _lookup_single_handle(
    client: httpx.AsyncClient,
    handle: str,
    known_person_handles: set[str],
    cache: dict[str, VerifiedTelegramContact | None],
) -> VerifiedTelegramContact | None:
    cache_key = handle.lower()
    if cache_key in cache:
        cached = cache[cache_key]
        if cached is None:
            return None
        return cached.model_copy()

    fallback = VerifiedTelegramContact(
        url=f"https://t.me/{handle}",
        handle=handle,
        kind="person" if cache_key in known_person_handles else "unknown",
        title=None,
        can_dm=cache_key in known_person_handles,
    )

    try:
        resp = await client.get(
            f"https://t.me/{handle}",
            follow_redirects=True,
            timeout=4.0,
        )
        if resp.status_code != 200:
            cache[cache_key] = fallback
            return fallback
        parsed = parse_tme_preview_html(resp.text, handle)
        cache[cache_key] = parsed
        return parsed
    except httpx.HTTPError:
        cache[cache_key] = fallback
        return fallback


async def verify_telegram_handles(
    client: httpx.AsyncClient,
    messenger_urls: list[str],
    known_person_handles: set[str] | None = None,
    cache: dict[str, VerifiedTelegramContact | None] | None = None,
) -> tuple[list[str], list[VerifiedTelegramContact]]:
    """Verify t.me URLs in parallel, drop nonexistent handles, and preserve WhatsApp links."""
    if not messenger_urls:
        return [], []

    known = {h.lower().lstrip("@") for h in (known_person_handles or set()) if h}
    shared_cache = cache if cache is not None else {}

    unique_handles: dict[str, str] = {}
    for url in messenger_urls:
        h = extract_tme_handle(url)
        if h:
            unique_handles.setdefault(h.lower(), h)

    fetched: dict[str, VerifiedTelegramContact | None] = {}
    if unique_handles:
        results = await asyncio.gather(
            *[
                _lookup_single_handle(client, h, known, shared_cache)
                for h in unique_handles.values()
            ]
        )
        for key, res in zip(unique_handles.keys(), results, strict=True):
            fetched[key] = res

    cleaned_urls: list[str] = []
    verified_contacts: list[VerifiedTelegramContact] = []
    seen_handles: set[str] = set()

    for url in messenger_urls:
        h = extract_tme_handle(url)
        if not h:
            cleaned_urls.append(url)
            continue
        key = h.lower()
        info = fetched.get(key)
        if info is None:
            # Nonexistent handle dropped cleanly
            continue
        if key not in seen_handles:
            seen_handles.add(key)
            cleaned_urls.append(info.url)
            verified_contacts.append(info)

    return cleaned_urls, verified_contacts
