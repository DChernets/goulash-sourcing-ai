"""Base interface and models for pluggable supplier discovery connectors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from backend.schemas import SourceType

DomainType = Literal["direct_site", "b2b_catalog", "social_or_media", "telegram_post"]


@dataclass(slots=True)
class RawCandidate:
    """Normalized candidate returned by any discovery connector."""

    source_type: SourceType
    source_label: str
    url: str
    domain: str
    domain_type: DomainType
    title: str | None = None
    snippet: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ConnectorOutput:
    """Discovery result bundle emitted by a connector."""

    source_type: SourceType
    candidates: list[RawCandidate] = field(default_factory=list)
    search_queries_used: list[str] = field(default_factory=list)
    raw_count: int = 0
    errors: list[str] = field(default_factory=list)


class SupplierConnector(ABC):
    """Abstract connector interface for Web, Sensor Telegram, 2GIS, or ERP sources."""

    source_type: SourceType

    @abstractmethod
    async def discover(
        self,
        category: str,
        city: str,
        requirements: list[str],
    ) -> ConnectorOutput:
        """Discover candidate suppliers for the given category, city, and requirements."""
