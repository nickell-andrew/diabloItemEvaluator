"""Tests for scrapers using mocked HTTP responses."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from d2eval.scraper.traderie import TraderieScraper
from d2eval.scraper.diablo2io import Diablo2IoScraper
from d2eval.scraper.d2trader import D2TraderScraper


# -- Traderie --

@pytest.mark.asyncio
async def test_traderie_scrape_item():
    """Test traderie scraper with mocked API response."""
    mock_response = {
        "listings": [
            {
                "id": 123,
                "itemName": "Harlequin Crest",
                "price": {"amount": 1, "currency": "Ber Rune"},
                "createdAt": "2024-01-15",
            },
            {
                "id": 124,
                "itemName": "Harlequin Crest",
                "price": "0.5 Ber",
                "createdAt": "2024-01-14",
            },
        ]
    }

    with respx.mock:
        respx.get("https://traderie.com/api/diablo2resurrected/listings").mock(
            return_value=httpx.Response(200, json=mock_response)
        )

        scraper = TraderieScraper()
        records = await scraper.scrape_item("Harlequin Crest", "Ladder SC")
        await scraper.close()

    assert len(records) == 2
    assert records[0].item_name == "Harlequin Crest"
    assert records[0].source == "traderie"
    assert "Ber" in records[0].price_raw


@pytest.mark.asyncio
async def test_traderie_handles_errors():
    """Test traderie gracefully handles HTTP errors."""
    with respx.mock:
        respx.get("https://traderie.com/api/diablo2resurrected/listings").mock(
            return_value=httpx.Response(500)
        )

        scraper = TraderieScraper()
        records = await scraper.scrape_item("Harlequin Crest", "Ladder SC")
        await scraper.close()

    assert records == []


# -- diablo2.io --

@pytest.mark.asyncio
async def test_diablo2io_scrape_item():
    """Test diablo2.io scraper with mocked HTML response."""
    mock_html = """
    <html><body>
        <h3 class="price-estimate">Average: 0.5 Ber</h3>
        <table>
            <tr class="price-row">
                <td>2024-01-15</td>
                <td>1 Ber</td>
            </tr>
        </table>
    </body></html>
    """

    with respx.mock:
        respx.get(url__regex=r".*diablo2\.io.*").mock(
            return_value=httpx.Response(200, text=mock_html)
        )

        scraper = Diablo2IoScraper()
        records = await scraper.scrape_item("Harlequin Crest", "Ladder SC")
        await scraper.close()

    # Should find at least the summary price
    assert len(records) >= 1
    assert any("Ber" in r.price_raw for r in records)


# -- d2trader --

@pytest.mark.asyncio
async def test_d2trader_scrape_item():
    """Test d2trader scraper with mocked HTML response."""
    mock_html = """
    <html><body>
        <table>
            <tr>
                <td class="item-name">Harlequin Crest</td>
                <td class="fg-price">250 fg</td>
            </tr>
        </table>
    </body></html>
    """

    with respx.mock:
        respx.get(url__regex=r".*d2trader\.net.*").mock(
            return_value=httpx.Response(200, text=mock_html)
        )

        scraper = D2TraderScraper()
        records = await scraper.scrape_item("Harlequin Crest", "Ladder SC")
        await scraper.close()

    assert len(records) >= 1
    assert any(r.price_fg == 250.0 for r in records)


@pytest.mark.asyncio
async def test_d2trader_rune_prices():
    """Test d2trader rune price page scraping."""
    mock_html = """
    <html><body>
        <table>
            <tr><td>Ber Rune</td><td>400 fg</td></tr>
            <tr><td>Jah Rune</td><td>380 fg</td></tr>
            <tr><td>Ist Rune</td><td>25 fg</td></tr>
        </table>
    </body></html>
    """

    with respx.mock:
        respx.get(url__regex=r".*d2trader\.net/rune-prices.*").mock(
            return_value=httpx.Response(200, text=mock_html)
        )

        scraper = D2TraderScraper()
        records = await scraper.scrape_rune_prices("Ladder SC")
        await scraper.close()

    assert len(records) == 3
    ber = next(r for r in records if "Ber" in r.item_name)
    assert ber.price_fg == 400.0


# -- d2jsp manual entry --

def test_d2jsp_manual_entry(seeded_db):
    """Test adding a manual fg price."""
    from d2eval.scraper.d2jsp import FgPriceEntry, add_fg_price

    entry = FgPriceEntry(
        item_name="Harlequin Crest",
        fg_amount=250,
    )
    obs_id = add_fg_price(seeded_db, entry, "Ladder SC", fg_per_ber=400.0)
    assert obs_id is not None

    # Verify it was saved
    row = seeded_db.execute(
        "SELECT * FROM price_observations WHERE id = ?", (obs_id,)
    ).fetchone()
    assert row is not None
    assert row["price_fg"] == 250
    assert row["price_hr"] == 250 / 400  # 0.625
    assert row["source"] == "d2jsp_manual"


def test_d2jsp_unknown_item(seeded_db):
    """Test adding fg price for unknown item returns None."""
    from d2eval.scraper.d2jsp import FgPriceEntry, add_fg_price

    entry = FgPriceEntry(item_name="Nonexistent Item XYZ", fg_amount=100)
    obs_id = add_fg_price(seeded_db, entry, "Ladder SC", fg_per_ber=400.0)
    assert obs_id is None
