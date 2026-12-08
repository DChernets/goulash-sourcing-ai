"""Optional 2GIS Places API 3.0 connector for city wholesale suppliers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import httpx

from backend.connectors.web_discovery import normalize_domain
from backend.pipeline.region_filter import is_ukrainian_supplier, text_matches_city
from backend.pipeline.scorer import score_supplier
from backend.pipeline.validators import normalize_emails, normalize_messengers, normalize_phones
from backend.schemas import EvidenceQuote, SupplierCard

TWOGIS_ITEMS_URL = "https://catalog.api.2gis.com/3.0/items"


class TwoGisConnector:
    """Async client for 2GIS Places API (`/3.0/items`), enabled when TWOGIS_API_KEY is set."""

    def __init__(self, api_key: str, max_items: int = 8, timeout: float = 10.0) -> None:
        self.api_key = api_key.strip()
        self.max_items = max_items
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def _parse_item(
        self,
        item: dict,
        search_id: str,
        city: str,
        requirements: list[str],
    ) -> SupplierCard | None:
        name = (item.get("name") or "").strip()
        if not name:
            return None
        item_id = str(item.get("id") or "").split("_", 1)[0]
        twogis_url = f"https://2gis.ru/firm/{item_id}" if item_id else "https://2gis.ru"

        address = (item.get("address_name") or "").strip() or None
        full_addr = (item.get("full_address_name") or "").strip()
        reviews_obj = item.get("reviews") or {}
        rating_raw = reviews_obj.get("general_rating")
        rating = float(rating_raw) if isinstance(rating_raw, (int, float)) else None
        reviews_cnt_raw = reviews_obj.get("general_review_count")
        reviews_count = int(reviews_cnt_raw) if isinstance(reviews_cnt_raw, int) else None

        phones_raw: list[str] = []
        emails_raw: list[str] = []
        messengers_raw: list[str] = []
        websites: list[str] = []

        for grp in item.get("contact_groups") or []:
            for contact in grp.get("contacts") or []:
                ctype = (contact.get("type") or "").lower()
                val = (contact.get("value") or contact.get("url") or "").strip()
                if not val:
                    continue
                if ctype == "phone":
                    phones_raw.append(val)
                elif ctype == "email":
                    emails_raw.append(val)
                elif ctype in ("telegram", "whatsapp"):
                    messengers_raw.append(val)
                elif ctype == "website":
                    websites.append(val)

        phones = normalize_phones(phones_raw)
        emails = normalize_emails(emails_raw)
        messengers = normalize_messengers(messengers_raw)

        primary_url = websites[0] if websites else twogis_url
        domain = normalize_domain(primary_url) if websites else "2gis.ru"

        if is_ukrainian_supplier(
            domain=domain,
            source_url=primary_url,
            company_name=name,
            address=full_addr or address,
            phones=phones,
            emails=emails,
            messengers=messengers,
        ):
            return None

        rubric_names = [
            r.get("name")
            for r in (item.get("rubrics") or [])
            if isinstance(r, dict) and r.get("name")
        ]
        summary = ", ".join(rubric_names) if rubric_names else "Организация из справочника 2GIS"

        evidence: list[EvidenceQuote] = []
        if address:
            evidence.append(
                EvidenceQuote(
                    field="delivery_terms",
                    quote=full_addr or address,
                    source_url=twogis_url,
                    verified=True,
                )
            )

        addr_text = full_addr or address or ""
        if not addr_text or text_matches_city(addr_text, city):
            city_match = [city]
            delivery_text = f"Адрес в {city}: {address}" if address else None
        else:
            city_match = [addr_text]
            delivery_text = f"Адрес: {address}" if address else None

        breakdown = score_supplier(
            supplier_type="wholesaler",
            target_city=city,
            city_or_regions=city_match,
            phones=phones,
            emails=emails,
            messengers=messengers,
            delivery_terms=delivery_text,
            min_order=None,
            price_info=None,
            certificates_and_compliance=[],
            dadata=None,
            requirements=requirements,
            product_assortment_summary=summary,
            rating=rating,
            reviews_count=reviews_count,
            address=full_addr or address,
        )

        return SupplierCard(
            id=uuid.uuid4().hex[:12],
            search_id=search_id,
            source_type="twogis",
            source_label="2GIS API",
            source_url=primary_url,
            domain=domain or "2gis.ru",
            company_name=name,
            supplier_type="wholesaler",
            city_or_regions=city_match,
            phones=phones,
            emails=emails,
            messengers=messengers,
            delivery_terms=f"Адрес: {address}" if address else None,
            product_assortment_summary=summary,
            evidence_quotes=evidence,
            dadata=None,
            score=breakdown.total,
            score_breakdown=breakdown,
            scraped_at=datetime.now(UTC),
            fetch_status="ok",
            subpages_crawled=0,
            rating=rating,
            reviews_count=reviews_count,
            address=full_addr or address,
            maps_url=twogis_url,
        )

    async def discover_suppliers(
        self,
        http_client: httpx.AsyncClient,
        search_id: str,
        category: str,
        city: str,
        requirements: list[str],
    ) -> tuple[list[SupplierCard], int, list[str]]:
        """Search 2GIS Places API and return validated SupplierCards."""
        if not self.enabled:
            return [], 0, []

        params = {
            "q": f"{category} {city}",
            "fields": "items.contact_groups,items.reviews,items.address,items.rubrics",
            "type": "branch",
            "page_size": str(self.max_items),
            "key": self.api_key,
        }
        try:
            resp = await http_client.get(TWOGIS_ITEMS_URL, params=params, timeout=self.timeout)
            if resp.status_code != 200:
                return [], 0, [f"2GIS API HTTP {resp.status_code}"]
            data = resp.json()
        except httpx.HTTPError as exc:
            return [], 0, [f"2GIS API error: {type(exc).__name__}: {exc}"]

        items = ((data.get("result") or {}).get("items") or []) if isinstance(data, dict) else []
        cards: list[SupplierCard] = []
        for item in items:
            card = self._parse_item(item, search_id=search_id, city=city, requirements=requirements)
            if card:
                cards.append(card)
        return cards, len(items), []
