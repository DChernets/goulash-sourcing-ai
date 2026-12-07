"""Pydantic v2 domain and API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SupplierType = Literal[
    "manufacturer",
    "distributor",
    "wholesaler",
    "b2b_catalog",
    "retail",
    "other",
]
SupplierStatus = Literal["new", "rfq_sent", "shortlist", "rejected"]
SourceType = Literal["web", "maps", "b2b", "sensor", "twogis"]
SearchStatus = Literal["pending", "running", "completed", "failed"]
TelegramEntityKind = Literal["person", "bot", "channel", "group", "unknown"]
ReviewSentiment = Literal["positive", "mixed", "negative", "not_found"]


class VerifiedTelegramContact(BaseModel):
    """Telegram handle classified by public t.me preview metadata."""

    url: str
    handle: str
    kind: TelegramEntityKind = "unknown"
    title: str | None = None
    can_dm: bool = False


class ReviewSource(BaseModel):
    """Real external URL where customer/partner reviews were found."""

    title: str
    url: str


class ReviewSnippet(BaseModel):
    """Concrete excerpt from a real online review for buyer inspection."""

    platform: str = ""
    author: str | None = None
    date: str | None = None
    rating: float | None = None
    quote: str
    url: str | None = None


class SupplierReputation(BaseModel):
    """Grounded online reputation and reviews summary for a supplier."""

    sentiment: ReviewSentiment = "not_found"
    rating_estimate: float | None = None
    summary: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    snippets: list[ReviewSnippet] = Field(default_factory=list)
    sources: list[ReviewSource] = Field(default_factory=list)
    checked_at: datetime


class SearchCreateRequest(BaseModel):
    """Payload to start a new supplier search."""

    category: str = Field(..., min_length=2, max_length=200)
    city: str = Field(..., min_length=2, max_length=100)
    requirements: list[str] = Field(default_factory=list)
    sources: list[SourceType] = Field(default_factory=lambda: ["web"])
    sync: bool = False


class EvidenceQuote(BaseModel):
    """Verbatim quote backing a specific extracted supplier field."""

    field: str
    quote: str
    source_url: str
    verified: bool = False


class DaDataProfile(BaseModel):
    """Official Russian legal entity metadata retrieved from DaData EGRUL/EGRIP."""

    inn: str
    ogrn: str | None = None
    kpp: str | None = None
    short_name: str | None = None
    full_name: str | None = None
    status: str | None = None
    registration_date: str | None = None
    age_years: float | None = None
    okved: str | None = None
    okved_name: str | None = None
    address: str | None = None
    management_name: str | None = None
    management_post: str | None = None
    match_method: str


class ScoreComponent(BaseModel):
    """One transparent component of the deterministic 0-100 supplier score."""

    key: str
    label: str
    points: int
    max_points: int
    reason: str


class ScoreBreakdown(BaseModel):
    """Full deterministic breakdown of supplier score and risk flags."""

    total: int
    components: list[ScoreComponent]
    risk_flags: list[str] = Field(default_factory=list)
    region_match: Literal["local", "federal", "unknown"] = "unknown"


class SupplierCard(BaseModel):
    """Full enriched, validated, and scored supplier card."""

    id: str
    search_id: str
    source_type: SourceType
    source_label: str
    source_url: str
    domain: str
    company_name: str
    legal_name: str | None = None
    inn: str | None = None
    supplier_type: SupplierType
    city_or_regions: list[str] = Field(default_factory=list)
    phones: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    messengers: list[str] = Field(default_factory=list)
    telegram_contacts: list[VerifiedTelegramContact] = Field(default_factory=list)
    min_order: str | None = None
    price_info: str | None = None
    delivery_terms: str | None = None
    certificates_and_compliance: list[str] = Field(default_factory=list)
    product_assortment_summary: str = ""
    evidence_quotes: list[EvidenceQuote] = Field(default_factory=list)
    dadata: DaDataProfile | None = None
    score: int = 0
    score_breakdown: ScoreBreakdown
    status: SupplierStatus = "new"
    notes: str = ""
    scraped_at: datetime
    is_stale: bool = False
    fetch_status: str = "ok"
    subpages_crawled: int = 0
    rating: float | None = None
    reviews_count: int | None = None
    address: str | None = None
    maps_url: str | None = None
    reputation: SupplierReputation | None = None


class SearchSummaryResponse(BaseModel):
    """Compact summary item for search history list."""

    id: str
    category: str
    city: str
    requirements: list[str] = Field(default_factory=list)
    sources: list[SourceType] = Field(default_factory=lambda: ["web"])
    status: SearchStatus
    error_message: str | None = None
    stats: dict[str, Any] = Field(default_factory=dict)
    suppliers_count: int = 0
    top_score: int | None = None
    is_preset: bool = False
    created_at: datetime
    completed_at: datetime | None = None


class SearchDetailResponse(BaseModel):
    """Full search record including sorted supplier cards and saved comparisons."""

    id: str
    category: str
    city: str
    requirements: list[str] = Field(default_factory=list)
    sources: list[SourceType] = Field(default_factory=lambda: ["web"])
    status: SearchStatus
    error_message: str | None = None
    stats: dict[str, Any] = Field(default_factory=dict)
    is_preset: bool = False
    created_at: datetime
    completed_at: datetime | None = None
    suppliers: list[SupplierCard] = Field(default_factory=list)
    comparisons: list[CompareResponse] = Field(default_factory=list)


class ProgressEvent(BaseModel):
    """Real-time SSE event emitted during search execution."""

    event: Literal[
        "discovery_started",
        "discovery_done",
        "site_progress",
        "supplier_ready",
        "dadata_done",
        "complete",
        "error",
    ]
    search_id: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime


class SupplierPatchRequest(BaseModel):
    """Partial update for buyer workflow status and private notes."""

    status: SupplierStatus | None = None
    notes: str | None = None


class RfqRequest(BaseModel):
    """Request to generate a tailored RFQ outreach draft for missing fields."""

    channel: Literal["telegram", "email"] = "telegram"
    company_name: str = Field(default="", max_length=150)
    volume_and_frequency: str = Field(default="", max_length=200)
    delivery_address: str = Field(default="", max_length=200)
    custom_requirements: list[str] = Field(default_factory=list)


class RfqResponse(BaseModel):
    """Tailored RFQ draft targeting only missing commercial/compliance fields."""

    supplier_id: str
    channel: Literal["telegram", "email"]
    subject: str | None = None
    message: str
    missing_fields: list[str] = Field(default_factory=list)


class CompareRequest(BaseModel):
    """Request to compare 2 to 4 selected suppliers side-by-side."""

    supplier_ids: list[str] = Field(..., min_length=2, max_length=4)


class SupplierCompareNote(BaseModel):
    """Per-supplier comparative takeaway."""

    supplier_id: str
    company_name: str = ""
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    best_for: str = ""


class CompareResponse(BaseModel):
    """Side-by-side comparison decision verdict."""

    id: str
    search_id: str
    supplier_ids: list[str]
    recommended_supplier_id: str
    recommendation_headline: str
    recommendation_reasoning: str
    per_supplier_notes: list[SupplierCompareNote] = Field(default_factory=list)
    checklist_before_order: list[str] = Field(default_factory=list)
    created_at: datetime
