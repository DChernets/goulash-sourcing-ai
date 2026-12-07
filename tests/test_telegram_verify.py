"""Unit tests for public t.me handle verification (person vs bot vs channel vs group)."""

from __future__ import annotations

import httpx
import pytest

from backend.pipeline.telegram_verify import (
    extract_tme_handle,
    parse_tme_preview_html,
    verify_telegram_handles,
)


def _make_tme_html(
    *,
    title: str | None = None,
    extra: str | None = None,
    action: str = "",
    preview: str = "",
) -> str:
    parts = ["<html><body>"]
    if title:
        parts.append(f'<div class="tgme_page_title"><span>{title}</span></div>')
    if extra:
        parts.append(f'<div class="tgme_page_extra">{extra}</div>')
    if action:
        parts.append(f'<a class="tgme_action_button_new">{action}</a>')
    if preview:
        parts.append(f'<a class="tgme_page_context_link">{preview}</a>')
    parts.append("</body></html>")
    return "\n".join(parts)


def test_parse_tme_preview_html_kinds() -> None:
    person = parse_tme_preview_html(
        _make_tme_html(
            title="Виктор Гросс Фуд",
            extra="@Gross_Food_manager",
            action="Send Message",
        ),
        "Gross_Food_manager",
    )
    assert person is not None
    assert person.kind == "person"
    assert person.can_dm is True
    assert person.title == "Виктор Гросс Фуд"

    bot = parse_tme_preview_html(
        _make_tme_html(title="Profood Bot", extra="@Profood_togliati_bot", action="Start Bot"),
        "Profood_togliati_bot",
    )
    assert bot is not None
    assert bot.kind == "bot"
    assert bot.can_dm is True

    channel = parse_tme_preview_html(
        _make_tme_html(title="GFC HoReCa", extra="1 924 subscribers", preview="Preview channel"),
        "gfcrussia",
    )
    assert channel is not None
    assert channel.kind == "channel"
    assert channel.can_dm is False

    group = parse_tme_preview_html(
        _make_tme_html(title="Опт чат", extra="37 674 members, 180 online"),
        "optlist_chat",
    )
    assert group is not None
    assert group.kind == "group"
    assert group.can_dm is False

    ru_group = parse_tme_preview_html(
        _make_tme_html(title="Чат поставщиков", extra="320 участников"),
        "suppliers_chat",
    )
    assert ru_group is not None
    assert ru_group.kind == "group"
    assert ru_group.can_dm is False

    invalid = parse_tme_preview_html(
        "<html><body><div>Not found</div></body></html>",
        "missing_user",
    )
    assert invalid is None


@pytest.mark.asyncio
async def test_verify_telegram_handles_filters_nonexistent_and_keeps_whatsapp() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.lstrip("/")
        if path == "Gross_Food_manager":
            return httpx.Response(
                200,
                text=_make_tme_html(
                    title="Виктор Гросс Фуд",
                    extra="@Gross_Food_manager",
                    action="Send Message",
                ),
            )
        if path == "gfcrussia":
            return httpx.Response(
                200,
                text=_make_tme_html(
                    title="GFC",
                    extra="1 924 subscribers",
                    preview="Preview channel",
                ),
            )
        if path == "Profood_togliati_bot":
            return httpx.Response(
                200,
                text=_make_tme_html(
                    title="Profood Bot",
                    extra="@Profood_togliati_bot",
                    action="Start Bot",
                ),
            )
        if path == "sensor_person_500":
            return httpx.Response(503, text="Service Unavailable")
        return httpx.Response(200, text="<html><body>If you have Telegram...</body></html>")

    assert extract_tme_handle("https://t.me/gfcrussia?start=1") == "gfcrussia"

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        cleaned, contacts = await verify_telegram_handles(
            client,
            [
                "https://t.me/gfcrussia",
                "https://t.me/gfcrussia?start=1",
                "https://t.me/Gross_Food_manager",
                "https://t.me/Profood_togliati_bot",
                "https://t.me/ghost_handle_9999",
                "https://t.me/sensor_person_500",
                "https://wa.me/79001234567",
            ],
            known_person_handles={"@sensor_person_500"},
        )

    assert "https://t.me/ghost_handle_9999" not in cleaned
    assert "https://wa.me/79001234567" in cleaned
    assert cleaned.count("https://t.me/gfcrussia") == 1

    by_handle = {c.handle: c for c in contacts}
    assert by_handle["gfcrussia"].kind == "channel"
    assert by_handle["gfcrussia"].can_dm is False
    assert by_handle["Gross_Food_manager"].kind == "person"
    assert by_handle["Gross_Food_manager"].can_dm is True
    assert by_handle["Profood_togliati_bot"].kind == "bot"
    assert by_handle["Profood_togliati_bot"].can_dm is True
    assert by_handle["sensor_person_500"].kind == "person"
    assert by_handle["sensor_person_500"].can_dm is True
