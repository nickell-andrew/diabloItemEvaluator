"""d2trader.net scraper.

Scrapes HTML pages for item price data. No API available.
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

BASE_URL = "https://d2trader.net"


class D2TraderScraper(BaseScraper):
    """Scraper for d2trader.net item prices."""

    def __init__(self):
        self._limiter = RateLimiter(max_requests=1, per_seconds=2.0)
        self._client: httpx.AsyncClient | None = None

    @property
    def source_name(self) -> str:
        return "d2trader"

    @property
    def rate_limit(self) -> tuple[int, float]:
        return (1, 2.0)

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
        """Scrape price page for a specific item."""
        await self._limiter.acquire()
        client = await self._get_client()

        # d2trader uses slug-based URLs
        slug = item_name.lower().replace(" ", "-").replace("'", "")
        # Try multiple URL patterns d2trader might use
        urls = [
            f"{BASE_URL}/item/{slug}-price/",
            f"{BASE_URL}/unique/{slug}-price/",
            f"{BASE_URL}/runeword/{slug}-price/",
            f"{BASE_URL}/{slug}/",
        ]

        for url in urls:
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    return self._parse_price_page(resp.text, item_name, economy)
            except httpx.HTTPError:
                continue

        logger.debug("d2trader: no page found for %s", item_name)
        return []

    async def scrape_category(self, category: str, economy: str) -> list[PriceRecord]:
        """Scrape category listing."""
        await self._limiter.acquire()
        client = await self._get_client()

        # d2trader has category pages
        category_urls = {
            "rune": f"{BASE_URL}/rune-prices/",
            "unique": f"{BASE_URL}/unique-items/",
            "runeword": f"{BASE_URL}/runewords/",
            "set": f"{BASE_URL}/set-items/",
        }
        url = category_urls.get(category)
        if not url:
            return []

        try:
            resp = await client.get(url)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("d2trader category scrape failed for %s: %s", category, e)
            return []

        return self._parse_category_page(resp.text, economy)

    async def scrape_rune_prices(self, economy: str) -> list[PriceRecord]:
        """Specifically scrape the rune prices page."""
        await self._limiter.acquire()
        client = await self._get_client()

        try:
            resp = await client.get(f"{BASE_URL}/rune-prices/")
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("d2trader rune prices scrape failed: %s", e)
            return []

        return self._parse_rune_prices_page(resp.text, economy)

    def _parse_price_page(
        self, html: str, item_name: str, economy: str
    ) -> list[PriceRecord]:
        """Parse an item price page."""
        records = []
        soup = BeautifulSoup(html, "html.parser")

        # Look for price information in tables and structured data
        for table in soup.select("table"):
            for row in table.select("tr"):
                cells = row.select("td, th")
                text = " ".join(c.get_text(strip=True) for c in cells)
                record = self._extract_price_from_text(text, item_name, economy)
                if record:
                    records.append(record)

        # Also check for price in structured elements
        for elem in soup.select(".price, .item-price, .fg-price, [data-price]"):
            text = elem.get_text(strip=True)
            record = self._extract_price_from_text(text, item_name, economy)
            if record:
                records.append(record)

        return records

    def _parse_category_page(
        self, html: str, economy: str
    ) -> list[PriceRecord]:
        """Parse a category listing page for item prices."""
        records = []
        soup = BeautifulSoup(html, "html.parser")

        for row in soup.select("table tr, .item-row, .item-entry"):
            text = row.get_text(" ", strip=True)
            if not text:
                continue

            # Try to extract item name and price from the row
            # Name is usually in the first link or bold text
            name_elem = row.select_one("a, strong, .item-name")
            if name_elem:
                item_name = name_elem.get_text(strip=True)
                record = self._extract_price_from_text(text, item_name, economy)
                if record:
                    records.append(record)

        return records

    def _parse_rune_prices_page(
        self, html: str, economy: str
    ) -> list[PriceRecord]:
        """Parse the rune prices page specifically."""
        records = []
        soup = BeautifulSoup(html, "html.parser")

        for row in soup.select("table tr"):
            cells = row.select("td")
            if len(cells) < 2:
                continue

            rune_name = cells[0].get_text(strip=True)
            if "rune" not in rune_name.lower() and not any(
                r in rune_name for r in [
                    "El", "Eld", "Tir", "Nef", "Eth", "Ith", "Tal", "Ral",
                    "Ort", "Thul", "Amn", "Sol", "Shael", "Dol", "Hel",
                    "Io", "Lum", "Ko", "Fal", "Lem", "Pul", "Um", "Mal",
                    "Ist", "Gul", "Vex", "Ohm", "Lo", "Sur", "Ber",
                    "Jah", "Cham", "Zod",
                ]
            ):
                continue

            # Extract fg price from subsequent cells
            for cell in cells[1:]:
                text = cell.get_text(strip=True)
                fg_match = re.search(r"(\d+[\d,]*\.?\d*)\s*(?:fg|forum\s*gold)?", text, re.IGNORECASE)
                if fg_match:
                    try:
                        fg_val = float(fg_match.group(1).replace(",", ""))
                        records.append(PriceRecord(
                            item_name=normalize_item_name(rune_name),
                            price_raw=text,
                            price_hr=None,
                            price_fg=fg_val,
                            roll_quality=None,
                            economy=economy,
                            source=self.source_name,
                            extra={"type": "rune_price"},
                        ))
                        break
                    except ValueError:
                        continue

        return records

    def _extract_price_from_text(
        self, text: str, item_name: str, economy: str
    ) -> PriceRecord | None:
        """Extract a price from free-form text."""
        if not text:
            return None

        # Try fg price
        fg_match = re.search(r"(\d+[\d,]*\.?\d*)\s*fg", text, re.IGNORECASE)
        fg_val = None
        if fg_match:
            try:
                fg_val = float(fg_match.group(1).replace(",", ""))
            except ValueError:
                pass

        # Try rune price
        rune_match = re.search(
            r"(\d+\.?\d*)\s*x?\s*(ber|jah|lo|sur|ohm|vex|gul|ist|mal|um|pul|hr)",
            text,
            re.IGNORECASE,
        )

        if not fg_val and not rune_match:
            return None

        price_raw = fg_match.group(0) if fg_match else (rune_match.group(0) if rune_match else text)

        return PriceRecord(
            item_name=normalize_item_name(item_name),
            price_raw=price_raw,
            price_hr=None,
            price_fg=fg_val,
            roll_quality=None,
            is_ethereal=detect_ethereal(text),
            economy=economy,
            source=self.source_name,
        )
