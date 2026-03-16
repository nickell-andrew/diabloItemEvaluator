"""Scraper scheduling - initial bulk scrape, on-demand refresh, periodic updates."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Any

from d2eval.config import AppConfig
from d2eval.db.queries import (
    get_economy_id,
    get_price_summary,
    insert_price_observation,
    recompute_price_summary,
)
from d2eval.scraper.base import BaseScraper, PriceRecord
from d2eval.scraper.normalizer import normalize_item_name
from d2eval.scraper.traderie import TraderieScraper
from d2eval.scraper.diablo2io import Diablo2IoScraper
from d2eval.scraper.d2trader import D2TraderScraper
from d2eval.valuation.rune_converter import parse_rune_price

logger = logging.getLogger(__name__)


class ScraperScheduler:
    """Manages scraping across all sources with scheduling."""

    def __init__(self, conn: sqlite3.Connection, config: AppConfig):
        self.conn = conn
        self.config = config
        self._scrapers: list[BaseScraper] = []
        self._stop_event = asyncio.Event()

        # Initialize scrapers
        self._scrapers.append(TraderieScraper())
        self._scrapers.append(Diablo2IoScraper())
        self._scrapers.append(D2TraderScraper())

    async def close(self) -> None:
        """Shutdown all scrapers."""
        self._stop_event.set()
        for scraper in self._scrapers:
            if hasattr(scraper, "close"):
                await scraper.close()

    async def scrape_item_all_sources(self, item_name: str) -> int:
        """Scrape a specific item from all sources. Returns total records saved."""
        economy = self.config.economy
        total = 0

        for scraper in self._scrapers:
            try:
                records = await scraper.scrape_item(item_name, economy)
                saved = self._save_records(records)
                total += saved
                logger.info(
                    "Scraped %d records for '%s' from %s",
                    saved, item_name, scraper.source_name,
                )
            except Exception as e:
                logger.warning(
                    "Scraper %s failed for '%s': %s",
                    scraper.source_name, item_name, e,
                )

        return total

    async def refresh_item_if_stale(self, item_name: str, item_id: int) -> bool:
        """Check if item's price data is stale and refresh if needed.

        Returns True if a refresh was triggered.
        """
        economy_id = get_economy_id(self.conn, self.config.economy)
        if not economy_id:
            return False

        summary = get_price_summary(self.conn, item_id, economy_id)
        threshold = timedelta(hours=self.config.scraper.refresh_threshold_hours)

        needs_refresh = False
        if not summary:
            needs_refresh = True
        elif summary.last_updated:
            last = datetime.fromisoformat(summary.last_updated)
            if datetime.utcnow() - last > threshold:
                needs_refresh = True

        if needs_refresh:
            logger.info("Refreshing prices for '%s' (stale)", item_name)
            await self.scrape_item_all_sources(item_name)
            return True

        return False

    async def initial_scrape(self, categories: list[str] | None = None) -> dict[str, int]:
        """Run initial bulk scrape across all sources and categories.

        This is meant to be run once on first launch.
        """
        if categories is None:
            categories = ["unique", "runeword", "rune", "set"]

        economy = self.config.economy
        results: dict[str, int] = {}

        for scraper in self._scrapers:
            scraper_total = 0
            for category in categories:
                if self._stop_event.is_set():
                    break
                try:
                    records = await scraper.scrape_category(category, economy)
                    saved = self._save_records(records)
                    scraper_total += saved
                    logger.info(
                        "Bulk scraped %d records for category '%s' from %s",
                        saved, category, scraper.source_name,
                    )
                except Exception as e:
                    logger.warning(
                        "Bulk scrape failed for %s/%s: %s",
                        scraper.source_name, category, e,
                    )
            results[scraper.source_name] = scraper_total

        return results

    async def periodic_refresh(self) -> None:
        """Background loop that periodically refreshes top traded items."""
        interval = self.config.scraper.periodic_refresh_hours * 3600

        while not self._stop_event.is_set():
            try:
                await asyncio.sleep(interval)
                if self._stop_event.is_set():
                    break

                logger.info("Starting periodic price refresh")
                await self._refresh_top_items()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Periodic refresh error: %s", e)

    async def _refresh_top_items(self) -> None:
        """Refresh prices for the most-traded items."""
        economy_id = get_economy_id(self.conn, self.config.economy)
        if not economy_id:
            return

        # Get top 100 items by observation count
        rows = self.conn.execute(
            """
            SELECT i.name FROM items i
            JOIN price_summary ps ON ps.item_id = i.id AND ps.economy_id = ?
            ORDER BY ps.observation_count DESC
            LIMIT 100
            """,
            (economy_id,),
        ).fetchall()

        for row in rows:
            if self._stop_event.is_set():
                break
            await self.scrape_item_all_sources(row["name"])

    def _save_records(self, records: list[PriceRecord]) -> int:
        """Save price records to the database. Returns count saved."""
        economy_id = get_economy_id(self.conn, self.config.economy)
        if not economy_id:
            return 0

        saved = 0
        for record in records:
            # Resolve item name to DB item
            item_row = self.conn.execute(
                "SELECT id FROM items WHERE name = ? COLLATE NOCASE",
                (record.item_name,),
            ).fetchone()

            if not item_row:
                # Try alias
                item_row = self.conn.execute(
                    """SELECT i.id FROM items i
                       JOIN item_aliases a ON a.item_id = i.id
                       WHERE a.alias = ? COLLATE NOCASE""",
                    (record.item_name,),
                ).fetchone()

            if not item_row:
                logger.debug("Unknown item from scraper: %s", record.item_name)
                continue

            item_id = item_row["id"]

            # Convert rune prices to HR if not already set
            hr_value = record.price_hr
            if hr_value is None and record.price_raw:
                hr_value = parse_rune_price(record.price_raw, self.conn, economy_id)

            # Convert fg to HR if we have fg but no HR
            if hr_value is None and record.price_fg:
                fg_per_ber = self.config.d2jsp.fg_per_ber
                hr_value = record.price_fg / fg_per_ber if fg_per_ber > 0 else None

            try:
                insert_price_observation(
                    self.conn,
                    item_id=item_id,
                    economy_id=economy_id,
                    source=record.source,
                    price_hr=hr_value,
                    price_fg=record.price_fg,
                    price_raw=record.price_raw,
                    roll_quality=record.roll_quality,
                    is_ethereal=int(record.is_ethereal),
                    listing_date=record.listing_date,
                )
                saved += 1

                # Recompute summary after each batch
                recompute_price_summary(self.conn, item_id, economy_id)
            except Exception as e:
                logger.debug("Failed to save price record: %s", e)

        self.conn.commit()
        return saved
