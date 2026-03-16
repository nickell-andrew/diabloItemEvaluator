"""Abstract base scraper and shared types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PriceRecord:
    """A single price observation from a trade site."""
    item_name: str
    price_raw: str            # Original price string, e.g. "2 Ist" or "450 fg"
    price_hr: float | None    # Value in Ber-equivalents
    price_fg: float | None    # Value in forum gold
    roll_quality: float | None  # 0.0-1.0 if discernible from listing
    is_ethereal: bool = False
    economy: str = "Ladder SC"
    source: str = ""
    listing_date: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class BaseScraper(ABC):
    """Abstract base for trade site scrapers."""

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Identifier for this scraper source (e.g. 'traderie')."""
        ...

    @property
    @abstractmethod
    def rate_limit(self) -> tuple[int, float]:
        """Return (max_requests, per_seconds)."""
        ...

    @abstractmethod
    async def scrape_item(self, item_name: str, economy: str) -> list[PriceRecord]:
        """Fetch current prices for a specific item."""
        ...

    @abstractmethod
    async def scrape_category(self, category: str, economy: str) -> list[PriceRecord]:
        """Bulk scrape a category of items (e.g. 'unique', 'runeword')."""
        ...
