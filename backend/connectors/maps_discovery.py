"""Google Maps supplier discovery via Gemini Google Maps Grounding."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from backend.connectors.base import (
    ConnectorOutput,
    RawCandidate,
    SupplierConnector,
)
from backend.connectors.web_discovery import classify_domain, normalize_domain
from backend.pipeline.region_filter import is_ukrainian_supplier
from backend.pipeline.validators import localize_ru_address

RETAIL_CHAIN_KEYWORDS = (
    "пятёрочка",
    "пятерочка",
    "магнит",
    "перекресток",
    "перекрёсток",
    "дикси",
    "красное & белое",
    "красное и белое",
    "фикс прайс",
    "fix price",
    "вкусвилл",
    "ашан",
    "лента гипермаркет",
    "светофор",
    "монетка",
    "бристоль",
)

RATING_RE = re.compile(r"([\d.]+)\s*(?:\((\d+)\s*reviews?\))?", re.IGNORECASE)


@dataclass(slots=True)
class MapsPlaceParsed:
    """Structured fields deterministically parsed from one GroundingChunkMaps entry."""

    title: str
    maps_url: str
    address: str | None
    rating: float | None
    reviews_count: int | None
    phone: str | None
    website: str | None
    description: str | None
    raw_text: str


def _clean_field_value(raw_line: str) -> str:
    val = re.sub(r"^\*\s*", "", raw_line).strip()
    if ":" in val:
        val = val.split(":", 1)[1].strip()
    val = val.strip("* ").strip()
    return val


def parse_maps_chunk(chunk: Any) -> MapsPlaceParsed | None:
    """Parse structured title, address, rating, phone, website, and URI from Maps chunk."""
    maps_obj = getattr(chunk, "maps", None)
    if not maps_obj:
        return None

    raw_title = (getattr(maps_obj, "title", None) or "").strip()
    title = re.sub(r"\s*-\s*Google Maps$", "", raw_title, flags=re.IGNORECASE).strip()
    maps_url = (getattr(maps_obj, "uri", None) or "").strip()
    raw_text = (getattr(maps_obj, "text", None) or "").strip()

    address: str | None = None
    rating: float | None = None
    reviews_count: int | None = None
    phone: str | None = None
    website: str | None = None
    description: str | None = None

    for line in raw_text.splitlines():
        clean = line.strip()
        low = clean.lower()
        if "**title:**" in low and not title:
            title = _clean_field_value(clean)
        elif "**address:**" in low:
            raw_addr = _clean_field_value(clean) or None
            address = localize_ru_address(raw_addr)
        elif "**rating:**" in low:
            val = _clean_field_value(clean)
            m = RATING_RE.search(val)
            if m:
                try:
                    rating = float(m.group(1))
                except ValueError:
                    rating = None
                if m.group(2):
                    reviews_count = int(m.group(2))
        elif "**phone:**" in low:
            phone = _clean_field_value(clean) or None
        elif "**website:**" in low:
            val = _clean_field_value(clean)
            if val.startswith(("http://", "https://")):
                website = val
            elif "." in val and " " not in val:
                website = f"https://{val}"
        elif "**description:**" in low:
            description = _clean_field_value(clean) or None

    if not title:
        return None

    return MapsPlaceParsed(
        title=title,
        maps_url=maps_url or "https://maps.google.com",
        address=address,
        rating=rating,
        reviews_count=reviews_count,
        phone=phone,
        website=website,
        description=description,
        raw_text=raw_text,
    )


def is_retail_chain(title: str, description: str | None) -> bool:
    """Filter out obvious consumer retail supermarkets from B2B sourcing."""
    haystack = f"{title} {description or ''}".lower()
    return any(kw in haystack for kw in RETAIL_CHAIN_KEYWORDS)


class GoogleMapsConnector(SupplierConnector):
    """Discovers verified wholesale depots and local HoReCa suppliers via Google Maps."""

    source_type = "maps"

    def __init__(
        self,
        genai_client: genai.Client,
        model: str = "gemini-3.5-flash-lite",
        max_candidates: int = 8,
    ) -> None:
        self.genai_client = genai_client
        self.model = model
        self.max_candidates = max_candidates

    async def discover(
        self,
        category: str,
        city: str,
        requirements: list[str],
    ) -> ConnectorOutput:
        """Query Google Maps grounding tool and extract verified local wholesaler records."""
        req_clause = f" Требования: {', '.join(requirements)}." if requirements else ""
        prompt = (
            f"Найди до 10 реальных оптовых баз, складов, производителей и дистрибьюторов HoReCa "
            f"по категории \"{category}\" в городе {city}, Россия.{req_clause} "
            "Исключи обычные розничные продуктовые магазины, супермаркеты у дома "
            "и компании из других стран (включая Украину)."
        )

        try:
            resp = await self.genai_client.aio.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_maps=types.GoogleMaps())],
                    temperature=0.1,
                ),
            )
        except genai_errors.APIError as exc:
            return ConnectorOutput(
                source_type="maps",
                errors=[f"Google Maps Grounding APIError {exc.code}: {exc.message}"],
            )
        except Exception as exc:
            return ConnectorOutput(
                source_type="maps",
                errors=[f"Google Maps Grounding failed: {type(exc).__name__}: {exc}"],
            )

        candidate = resp.candidates[0] if resp.candidates else None
        grounding_meta = getattr(candidate, "grounding_metadata", None)
        raw_chunks = getattr(grounding_meta, "grounding_chunks", None) or []

        candidates: list[RawCandidate] = []
        seen_keys: set[str] = set()

        for ch in raw_chunks:
            place = parse_maps_chunk(ch)
            if not place:
                continue
            if is_retail_chain(place.title, place.description):
                continue

            website_url = place.website
            website_domain = normalize_domain(website_url) if website_url else ""
            if is_ukrainian_supplier(
                domain=website_domain,
                source_url=website_url,
                company_name=place.title,
                address=place.address,
                phones=[place.phone] if place.phone else (),
                product_assortment_summary=place.description,
            ):
                continue
            dom_type = classify_domain(website_domain) if website_domain else "social_or_media"
            has_usable_site = bool(website_url and website_domain and dom_type != "social_or_media")

            dedupe_key = website_domain if has_usable_site else place.title.lower()
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)

            target_url = website_url if has_usable_site else place.maps_url
            target_domain = website_domain if has_usable_site else "maps.google.com"

            candidates.append(
                RawCandidate(
                    source_type="maps",
                    source_label="Карты и справочники",
                    url=target_url or "https://maps.google.com",
                    domain=target_domain,
                    domain_type=dom_type if has_usable_site else "direct_site",
                    title=place.title,
                    snippet=place.description,
                    extra={
                        "has_usable_site": has_usable_site,
                        "maps_title": place.title,
                        "maps_url": place.maps_url,
                        "address": place.address,
                        "rating": place.rating,
                        "reviews_count": place.reviews_count,
                        "phone": place.phone,
                        "description": place.description,
                        "raw_text": place.raw_text,
                    },
                )
            )
            if len(candidates) >= self.max_candidates:
                break

        return ConnectorOutput(
            source_type="maps",
            candidates=candidates,
            raw_count=len(raw_chunks),
            errors=[],
        )
