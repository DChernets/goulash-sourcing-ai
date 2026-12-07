"""DaData EGRUL/EGRIP counterparty verification and enrichment."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import httpx

from backend.schemas import DaDataProfile

DADATA_FIND_BY_ID_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party"
DADATA_SUGGEST_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/party"
DADATA_SUGGEST_ADDRESS_URL = (
    "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/address"
)

OPF_PREFIX_RE = re.compile(
    r"\b(?:общество с ограниченной ответственностью|акционерное общество|"
    r"закрытое акционерное общество|открытое акционерное общество|"
    r"публичное акционерное общество|индивидуальный предприниматель|"
    r"ооо|зао|оао|пао|ао|ип|тд|торговый дом)\b",
    re.IGNORECASE,
)


def normalize_legal_core(name: str) -> str:
    """Strip OPF markers, quotes, and punctuation for strict company-name matching."""
    cleaned = name.lower().replace("ё", "е")
    cleaned = OPF_PREFIX_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[^a-zа-я0-9\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_dadata_suggestion(suggestion: dict, match_method: str) -> DaDataProfile | None:
    data = suggestion.get("data") or {}
    inn = data.get("inn")
    if not inn:
        return None

    name_obj = data.get("name") or {}
    state_obj = data.get("state") or {}
    address_obj = data.get("address") or {}
    mgmt_obj = data.get("management") or {}

    reg_ms = state_obj.get("registration_date")
    reg_date_str: str | None = None
    age_years: float | None = None
    if isinstance(reg_ms, (int, float)) and reg_ms > 0:
        reg_dt = datetime.fromtimestamp(reg_ms / 1000.0, tz=UTC)
        reg_date_str = reg_dt.strftime("%Y-%m-%d")
        age_years = round(max(0.0, (datetime.now(UTC) - reg_dt).days / 365.25), 1)

    okved_code = data.get("okved")
    okved_name: str | None = None
    for item in data.get("okveds") or []:
        if isinstance(item, dict) and (item.get("main") or item.get("code") == okved_code):
            okved_name = item.get("name")
            if item.get("main"):
                break

    return DaDataProfile(
        inn=inn,
        ogrn=data.get("ogrn"),
        kpp=data.get("kpp"),
        short_name=name_obj.get("short_with_opf") or suggestion.get("value"),
        full_name=name_obj.get("full_with_opf"),
        status=state_obj.get("status"),
        registration_date=reg_date_str,
        age_years=age_years,
        okved=okved_code,
        okved_name=okved_name,
        address=address_obj.get("value"),
        management_name=mgmt_obj.get("name"),
        management_post=mgmt_obj.get("post"),
        match_method=match_method,
    )


def select_unambiguous_suggest(
    suggestions: list[dict],
    query_legal_name: str,
    city: str | None = None,
) -> dict | None:
    """Return a suggestion only if its normalized legal core matches unambiguously."""
    target_core = normalize_legal_core(query_legal_name)
    if len(target_core) < 3:
        return None

    exact_matches: list[dict] = []
    for sug in suggestions:
        data = sug.get("data") or {}
        name_obj = data.get("name") or {}
        candidates = [
            name_obj.get("short_with_opf") or "",
            name_obj.get("full_with_opf") or "",
            name_obj.get("short") or "",
            sug.get("value") or "",
        ]
        if any(normalize_legal_core(c) == target_core for c in candidates if c):
            exact_matches.append(sug)

    if not exact_matches:
        return None
    if len(exact_matches) == 1:
        return exact_matches[0]

    # Tie-break by city when multiple legal entities share the exact same name
    if city:
        city_stem = city.strip().lower()
        if len(city_stem) >= 5 and city_stem[-1] in "аяьи":
            city_stem = city_stem[:-1]
        city_matches = [
            s
            for s in exact_matches
            if city_stem
            in (((s.get("data") or {}).get("address") or {}).get("value") or "").lower()
        ]
        unique_inns = {
            (s.get("data") or {}).get("inn")
            for s in city_matches
            if (s.get("data") or {}).get("inn")
        }
        if len(city_matches) == 1 or len(unique_inns) == 1 and city_matches:
            return city_matches[0]

    return None


class DaDataEnricher:
    """Async client for DaData EGRUL/EGRIP lookup by INN or unambiguous legal name."""

    def __init__(self, api_key: str, timeout: float = 10.0) -> None:
        self.api_key = api_key.strip()
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def enrich(
        self,
        client: httpx.AsyncClient,
        inn: str | None,
        legal_name: str | None,
        city: str | None = None,
    ) -> DaDataProfile | None:
        """Look up legal entity by validated INN, or strictly disambiguated legal_name."""
        if not self.enabled:
            return None

        if inn:
            try:
                resp = await client.post(
                    DADATA_FIND_BY_ID_URL,
                    headers=self._headers(),
                    json={"query": inn},
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    suggestions = resp.json().get("suggestions") or []
                    if suggestions:
                        return _parse_dadata_suggestion(suggestions[0], "inn_exact")
            except httpx.HTTPError:
                return None

        if legal_name:
            try:
                resp = await client.post(
                    DADATA_SUGGEST_URL,
                    headers=self._headers(),
                    json={"query": legal_name, "count": 5},
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    suggestions = resp.json().get("suggestions") or []
                    chosen = select_unambiguous_suggest(suggestions, legal_name, city=city)
                    if chosen:
                        return _parse_dadata_suggestion(chosen, "legal_name_suggest")
            except httpx.HTTPError:
                return None

        return None

    async def suggest_cities(
        self,
        client: httpx.AsyncClient,
        query: str,
        count: int = 7,
    ) -> list[dict[str, str]]:
        """Return Russian city/settlement suggestions via DaData FIAS address suggest."""
        cleaned = (query or "").strip()
        if not self.enabled or len(cleaned) < 2:
            return []

        try:
            resp = await client.post(
                DADATA_SUGGEST_ADDRESS_URL,
                headers=self._headers(),
                json={
                    "query": cleaned,
                    "from_bound": {"value": "city"},
                    "to_bound": {"value": "city"},
                    "locations": [{"country": "Россия"}],
                    "count": max(1, min(count, 10)),
                },
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                return []
            suggestions = resp.json().get("suggestions") or []
        except httpx.HTTPError:
            return []

        seen: set[str] = set()
        cities: list[dict[str, str]] = []
        for sug in suggestions:
            data = sug.get("data") or {}
            city_name = (
                data.get("city") or data.get("settlement") or data.get("region") or ""
            ).strip()
            if not city_name:
                continue
            key = city_name.lower()
            if key in seen:
                continue
            seen.add(key)
            region = (data.get("region_with_type") or "").strip()
            cities.append({"city": city_name, "region": region})
        return cities
