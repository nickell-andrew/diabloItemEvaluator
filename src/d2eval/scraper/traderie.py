"""Traderie.com scraper using their undocumented JSON API."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from d2eval.scraper.base import BaseScraper, PriceRecord
from d2eval.scraper.normalizer import normalize_item_name, detect_ethereal
from d2eval.scraper.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)

# Traderie's internal game ID for D2R
GAME_SLUG = "diablo2resurrected"
BASE_URL = f"https://traderie.com/api/{GAME_SLUG}"

# Traderie category IDs (reverse-engineered from their frontend)
CATEGORY_IDS = {
    "unique": "unique",
    "set": "set",
    "runeword": "runeword",
    "rune": "rune",
    "charm": "charm",
}


class TraderieScraper(BaseScraper):
    """Scraper for traderie.com using their undocumented API.

    Requires an auth token obtained from browser session.
    Set `auth_token` in config or pass to constructor.
    """

    def __init__(self, auth_token: str | None = None):
        self._auth_token = auth_token
        self._limiter = RateLimiter(max_requests=1, per_seconds=2.0)
        self._client: httpx.AsyncClient | None = None

    @property
    def source_name(self) -> str:
        return "traderie"

    @property
    def rate_limit(self) -> tuple[int, float]:
        return (1, 2.0)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            }
            if self._auth_token:
                headers["Authorization"] = self._auth_token
            self._client = httpx.AsyncClient(
                headers=headers,
                timeout=30.0,
                follow_redirects=True,
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def scrape_item(self, item_name: str, economy: str) -> list[PriceRecord]:
        """Search traderie for listings of a specific item."""
        await self._limiter.acquire()
        client = await self._get_client()

        try:
            # Search for the item
            resp = await client.get(
                f"{BASE_URL}/listings",
                params={
                    "search": item_name,
                    "limit": 20,
                    "sort": "recent",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, Exception) as e:
            logger.warning("Traderie scrape failed for %s: %s", item_name, e)
            return []

        return self._parse_listings(data, economy)

    async def scrape_category(self, category: str, economy: str) -> list[PriceRecord]:
        """Scrape all listings in a category."""
        await self._limiter.acquire()
        client = await self._get_client()

        cat_id = CATEGORY_IDS.get(category, category)
        try:
            resp = await client.get(
                f"{BASE_URL}/listings",
                params={
                    "category": cat_id,
                    "limit": 50,
                    "sort": "recent",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, Exception) as e:
            logger.warning("Traderie category scrape failed for %s: %s", category, e)
            return []

        return self._parse_listings(data, economy)

    def _parse_listings(self, data: Any, economy: str) -> list[PriceRecord]:
        """Parse traderie API response into PriceRecords."""
        records = []

        # Traderie response structure varies; handle both list and dict
        listings = data if isinstance(data, list) else data.get("listings", data.get("data", []))
        if not isinstance(listings, list):
            return records

        for listing in listings:
            try:
                item_name = listing.get("itemName", listing.get("name", ""))
                if not item_name:
                    continue

                # Extract price - traderie uses various formats
                price_raw = self._extract_price(listing)
                if not price_raw:
                    continue

                is_eth = detect_ethereal(item_name) or listing.get("ethereal", False)

                records.append(PriceRecord(
                    item_name=normalize_item_name(item_name),
                    price_raw=price_raw,
                    price_hr=None,  # Converted later via rune_converter
                    price_fg=None,
                    roll_quality=None,
                    is_ethereal=is_eth,
                    economy=economy,
                    source=self.source_name,
                    listing_date=listing.get("createdAt", listing.get("date")),
                    extra={"traderie_id": listing.get("id")},
                ))
            except Exception as e:
                logger.debug("Failed to parse traderie listing: %s", e)
                continue

        return records

    def _extract_price(self, listing: dict) -> str:
        """Extract price string from a traderie listing."""
        # Traderie stores prices in various formats
        price = listing.get("price", listing.get("askingPrice", ""))
        if isinstance(price, dict):
            # Structured price: {"amount": 2, "currency": "Ber Rune"}
            amount = price.get("amount", 1)
            currency = price.get("currency", price.get("item", ""))
            return f"{amount} {currency}"
        if isinstance(price, (int, float)):
            return str(price)
        return str(price) if price else ""
