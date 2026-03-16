"""diablo2.io price check scraper.

Scrapes the HTML price check tool at diablo2.io/price-check/.
No official price API exists - only the dclone tracker has a public API.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup

from d2eval.scraper.base import BaseScraper, PriceRecord
from d2eval.scraper.normalizer import normalize_item_name, detect_ethereal
from d2eval.scraper.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)

BASE_URL = "https://diablo2.io"
PRICE_CHECK_URL = f"{BASE_URL}/price-check/"

# Map our economy names to diablo2.io query params
ECONOMY_PARAMS = {
    "Ladder SC": {"ladder": "1", "hc": "0"},
    "Ladder HC": {"ladder": "1", "hc": "1"},
    "Non-Ladder SC": {"ladder": "0", "hc": "0"},
    "Non-Ladder HC": {"ladder": "0", "hc": "1"},
}


class Diablo2IoScraper(BaseScraper):
    """Scraper for diablo2.io price check tool."""

    def __init__(self):
        self._limiter = RateLimiter(max_requests=1, per_seconds=3.0)
        self._client: httpx.AsyncClient | None = None

    @property
    def source_name(self) -> str:
        return "diablo2io"

    @property
    def rate_limit(self) -> tuple[int, float]:
        return (1, 3.0)

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "text/html,application/xhtml+xml",
                },
                timeout=30.0,
                follow_redirects=True,
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def scrape_item(self, item_name: str, economy: str) -> list[PriceRecord]:
        """Scrape price check page for a specific item."""
        await self._limiter.acquire()
        client = await self._get_client()

        params = dict(ECONOMY_PARAMS.get(economy, ECONOMY_PARAMS["Ladder SC"]))
        # diablo2.io uses URL slug format for item names
        item_slug = item_name.lower().replace(" ", "-").replace("'", "")
        url = f"{PRICE_CHECK_URL}{item_slug}/"

        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("diablo2.io scrape failed for %s: %s", item_name, e)
            return []

        return self._parse_price_page(resp.text, item_name, economy)

    async def scrape_category(self, category: str, economy: str) -> list[PriceRecord]:
        """Scrape category listing page."""
        await self._limiter.acquire()
        client = await self._get_client()

        # diablo2.io has category pages like /uniques/, /sets/, etc.
        category_slugs = {
            "unique": "uniques",
            "set": "sets",
            "runeword": "runewords",
            "rune": "runes",
        }
        slug = category_slugs.get(category, category)
        url = f"{BASE_URL}/{slug}/"

        try:
            resp = await client.get(url)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("diablo2.io category scrape failed for %s: %s", category, e)
            return []

        # Parse item list and get names for individual scraping
        soup = BeautifulSoup(resp.text, "html.parser")
        item_links = soup.select("a[href*='/price-check/']")
        item_names = []
        for link in item_links[:50]:  # Limit to 50 items per category
            text = link.get_text(strip=True)
            if text:
                item_names.append(text)

        # Scrape each item individually (rate-limited)
        records = []
        for name in item_names:
            item_records = await self.scrape_item(name, economy)
            records.extend(item_records)

        return records

    def _parse_price_page(
        self, html: str, item_name: str, economy: str
    ) -> list[PriceRecord]:
        """Parse a diablo2.io price check HTML page."""
        records = []
        soup = BeautifulSoup(html, "html.parser")

        # Look for price check result entries
        # diablo2.io typically shows recent trades in a table or list
        price_entries = soup.select(".price-check-entry, .trade-entry, tr.price-row")

        if not price_entries:
            # Try alternative selectors - the site structure may vary
            price_entries = soup.select("table tr")

        for entry in price_entries:
            try:
                record = self._parse_entry(entry, item_name, economy)
                if record:
                    records.append(record)
            except Exception as e:
                logger.debug("Failed to parse diablo2.io entry: %s", e)

        # Also try to extract the summary/average price shown at top
        summary = self._extract_summary_price(soup, item_name, economy)
        if summary:
            records.append(summary)

        return records

    def _parse_entry(
        self, entry: Any, item_name: str, economy: str
    ) -> PriceRecord | None:
        """Parse a single trade entry from the page."""
        text = entry.get_text(" ", strip=True)
        if not text or len(text) < 5:
            return None

        # Look for rune-denominated prices
        price_match = re.search(
            r"(\d+\.?\d*)\s*x?\s*(ber|jah|lo|sur|ohm|vex|gul|ist|mal|um|pul|hr)",
            text,
            re.IGNORECASE,
        )
        if not price_match:
            return None

        price_raw = price_match.group(0)
        is_eth = detect_ethereal(text)

        # Try to extract date
        date_match = re.search(r"(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4})", text)
        listing_date = date_match.group(1) if date_match else None

        return PriceRecord(
            item_name=normalize_item_name(item_name),
            price_raw=price_raw,
            price_hr=None,
            price_fg=None,
            roll_quality=None,
            is_ethereal=is_eth,
            economy=economy,
            source=self.source_name,
            listing_date=listing_date,
        )

    def _extract_summary_price(
        self, soup: BeautifulSoup, item_name: str, economy: str
    ) -> PriceRecord | None:
        """Extract the summary/average price from the page header."""
        # diablo2.io often shows an average price estimate
        for tag in soup.select(".price-estimate, .avg-price, .price-summary, h3, h4"):
            text = tag.get_text(strip=True)
            price_match = re.search(
                r"(\d+\.?\d*)\s*x?\s*(ber|jah|lo|sur|ohm|vex|gul|ist|hr)",
                text,
                re.IGNORECASE,
            )
            if price_match:
                return PriceRecord(
                    item_name=normalize_item_name(item_name),
                    price_raw=price_match.group(0),
                    price_hr=None,
                    price_fg=None,
                    roll_quality=None,
                    is_ethereal=False,
                    economy=economy,
                    source=self.source_name,
                    extra={"type": "summary"},
                )
        return None
