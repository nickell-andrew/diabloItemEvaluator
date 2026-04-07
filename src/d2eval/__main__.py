"""CLI entry point for d2eval."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from d2eval.config import CONFIG_DIR, DATA_DIR, DB_PATH, load_config
from d2eval.db.connection import get_connection
from d2eval.db.queries import (
    get_items_by_category,
    get_stat_ranges,
    search_items_fts,
    search_items_by_alias,
)
from d2eval.valuation.engine import valuate_item
from d2eval.valuation.rune_converter import hr_to_rune_string


def cmd_lookup(args: argparse.Namespace) -> None:
    """Look up an item by name and show its valuation."""
    config = load_config()
    conn = get_connection(DB_PATH, init_schema=False)

    item_name = " ".join(args.name)
    valuation = valuate_item(
        recognized_name=item_name,
        recognized_stats=None,
        conn=conn,
        economy=config.economy,
    )

    if not valuation:
        # Try to at least show item info without price
        alias_match = search_items_by_alias(conn, item_name)
        if alias_match:
            item = alias_match
        else:
            results = search_items_fts(conn, item_name, limit=5)
            if results:
                item = results[0]
            else:
                print(f"No item found matching '{item_name}'")
                conn.close()
                return

        print(f"Item: {item.name}")
        print(f"  Category: {item.category}")
        if item.base_type:
            print(f"  Base: {item.base_type}")
        print(f"  Size: {item.inv_width}x{item.inv_height}")
        if item.max_stack > 1:
            print(f"  Stacks to: {item.max_stack}")

        ranges = get_stat_ranges(conn, item.id)
        if ranges:
            print("  Stats:")
            for r in ranges:
                if r.is_variable and r.min_value != r.max_value:
                    print(f"    {r.stat_name}: {r.min_value}-{r.max_value}")
                elif r.min_value is not None:
                    print(f"    {r.stat_name}: {r.min_value}")

        print(f"\n  No price data available for {config.economy}")
    else:
        _print_valuation(valuation)

    conn.close()


def cmd_search(args: argparse.Namespace) -> None:
    """Search for items matching a query."""
    conn = get_connection(DB_PATH, init_schema=False)
    query = " ".join(args.query)
    results = search_items_fts(conn, query, limit=args.limit)

    if not results:
        print(f"No items found matching '{query}'")
    else:
        print(f"Found {len(results)} items matching '{query}':")
        for item in results:
            suffix = f" ({item.base_type})" if item.base_type else ""
            print(f"  [{item.category}] {item.name}{suffix}")

    conn.close()


def cmd_stats(args: argparse.Namespace) -> None:
    """Show database statistics."""
    conn = get_connection(DB_PATH, init_schema=False)

    categories = ["unique", "set", "runeword", "rune", "gem"]
    print("Database Statistics:")
    total = 0
    for cat in categories:
        items = get_items_by_category(conn, cat)
        count = len(items)
        total += count
        print(f"  {cat}: {count} items")
    print(f"  Total: {total} items")

    # Count aliases
    alias_count = conn.execute("SELECT COUNT(*) as cnt FROM item_aliases").fetchone()
    print(f"  Aliases: {alias_count['cnt']}")

    # Count price observations
    obs_count = conn.execute("SELECT COUNT(*) as cnt FROM price_observations").fetchone()
    print(f"  Price observations: {obs_count['cnt']}")

    conn.close()


def cmd_seed(args: argparse.Namespace) -> None:
    """Seed the database from d2data files."""
    # Import here to avoid circular dependency
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))
    from scripts.seed_db import seed_database

    print("Seeding database...")
    counts = seed_database(DB_PATH if not args.db else Path(args.db))
    for category, count in counts.items():
        print(f"  {category}: {count}")
    print("Done!")


def cmd_scrape(args: argparse.Namespace) -> None:
    """Scrape prices from trade sites."""
    config = load_config()
    conn = get_connection(DB_PATH, init_schema=False)

    from d2eval.scraper.scheduler import ScraperScheduler
    scheduler = ScraperScheduler(conn, config)

    async def _run():
        try:
            if args.target and args.target.lower() != "all":
                item_name = args.target
                print(f"Scraping prices for '{item_name}'...")
                count = await scheduler.scrape_item_all_sources(item_name)
                print(f"  Saved {count} price records")
            else:
                print(f"Running bulk scrape for categories: {args.categories}")
                print("This may take a while due to rate limiting...")
                results = await scheduler.initial_scrape(args.categories)
                for source, count in results.items():
                    print(f"  {source}: {count} records")
        finally:
            await scheduler.close()

    asyncio.run(_run())
    conn.close()


def cmd_fg(args: argparse.Namespace) -> None:
    """Add a Forum Gold price manually."""
    config = load_config()
    conn = get_connection(DB_PATH, init_schema=False)

    from d2eval.scraper.d2jsp import FgPriceEntry, add_fg_price
    from d2eval.scraper.normalizer import normalize_item_name

    item_name = normalize_item_name(" ".join(args.name), conn)
    entry = FgPriceEntry(
        item_name=item_name,
        fg_amount=args.price,
        is_ethereal=args.eth,
        roll_quality=args.quality,
    )

    obs_id = add_fg_price(conn, entry, config.economy, config.d2jsp.fg_per_ber)
    if obs_id:
        hr_val = args.price / config.d2jsp.fg_per_ber
        print(f"Added: {item_name} = {args.price} fg (~{hr_val:.3f} HR)")
    else:
        print(f"Item '{item_name}' not found in database")

    conn.close()


def cmd_run(args: argparse.Namespace) -> None:
    """Launch the overlay GUI application."""
    from d2eval.app import D2EvalApp
    from d2eval.config import load_config

    config = load_config()
    if args.economy:
        config.economy = args.economy

    demo = getattr(args, "demo", False)
    if demo:
        print("Starting in demo mode...")
        print("A browser window with D2R tooltips will open.")
        print("The overlay will capture from that window.\n")

    app = D2EvalApp(config, demo=demo)
    sys.exit(app.run())


def _print_valuation(v) -> None:
    """Pretty-print a Valuation result."""
    print(f"Item: {v.item_name}")
    print(f"  Category: {v.category}")
    if v.base_type:
        print(f"  Base: {v.base_type}")
    print(f"  Match confidence: {v.match_confidence:.0%}")
    print(f"  Roll quality: {v.roll_label} ({v.roll_quality:.0%})")
    print(f"  Portability: {v.portability}")
    print()

    if v.expected_hr is not None:
        print(f"  Valuation ({v.economy}):")
        print(f"    Expected value: {v.expected_hr:.3f} HR ({v.expected_runes})")
        if v.suggested_price_hr:
            print(f"    Suggested price: {v.suggested_price_hr:.3f} HR")
        if v.quick_sell_hr:
            print(f"    Quick sell: {v.quick_sell_hr:.3f} HR ({v.quick_sell_runes})")
        if v.ceiling_hr:
            print(f"    Ceiling (perfect): {v.ceiling_hr:.3f} HR")
        if v.trade_frequency:
            print(f"    Trade frequency: {v.trade_frequency}")
        print(f"    Based on: {v.observation_count} observations")
    else:
        print(f"  {v.note}")


def _ensure_dirs() -> None:
    """Create user config and data directories on first run."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def main():
    _ensure_dirs()
    parser = argparse.ArgumentParser(
        prog="d2eval",
        description="D2R Item Evaluator - Diablo II: Resurrected companion app",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # lookup
    lookup_parser = subparsers.add_parser("lookup", help="Look up an item by name")
    lookup_parser.add_argument("name", nargs="+", help="Item name (e.g., 'Harlequin Crest' or 'shako')")

    # search
    search_parser = subparsers.add_parser("search", help="Search for items")
    search_parser.add_argument("query", nargs="+", help="Search query")
    search_parser.add_argument("-n", "--limit", type=int, default=10, help="Max results")

    # stats
    subparsers.add_parser("stats", help="Show database statistics")

    # seed
    seed_parser = subparsers.add_parser("seed", help="Seed database from d2data")
    seed_parser.add_argument("--db", help="Custom database path")

    # scrape
    scrape_parser = subparsers.add_parser("scrape", help="Scrape prices from trade sites")
    scrape_parser.add_argument("target", nargs="?", default=None,
                               help="Item name to scrape, or 'all' for bulk scrape")
    scrape_parser.add_argument("--categories", nargs="+",
                               default=["unique", "runeword", "rune", "set"],
                               help="Categories for bulk scrape")

    # run - launch overlay GUI
    run_parser = subparsers.add_parser("run", help="Launch the overlay GUI")
    run_parser.add_argument("--economy", help="Economy (e.g., 'Ladder SC')")
    run_parser.add_argument("--demo", action="store_true",
                            help="Demo mode: open a browser with tooltip images and capture from it")

    # demo - shortcut for `run --demo`
    demo_parser = subparsers.add_parser("demo", help="Launch in demo mode (captures from a browser window)")
    demo_parser.add_argument("--economy", help="Economy (e.g., 'Ladder SC')")

    # fg - add forum gold prices manually
    fg_parser = subparsers.add_parser("fg", help="Add a d2jsp Forum Gold price manually")
    fg_parser.add_argument("name", nargs="+", help="Item name")
    fg_parser.add_argument("--price", type=float, required=True, help="Price in Forum Gold")
    fg_parser.add_argument("--eth", action="store_true", help="Item is ethereal")
    fg_parser.add_argument("--quality", type=float, help="Roll quality 0.0-1.0")

    args = parser.parse_args()

    if args.command == "run":
        cmd_run(args)
    elif args.command == "demo":
        args.demo = True
        cmd_run(args)
    elif args.command == "lookup":
        cmd_lookup(args)
    elif args.command == "search":
        cmd_search(args)
    elif args.command == "stats":
        cmd_stats(args)
    elif args.command == "seed":
        cmd_seed(args)
    elif args.command == "scrape":
        cmd_scrape(args)
    elif args.command == "fg":
        cmd_fg(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
