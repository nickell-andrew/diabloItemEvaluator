"""Fuzzy match recognized items to canonical database items."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from thefuzz import fuzz

from d2eval.db.queries import (
    ItemRecord,
    search_items_by_alias,
    search_items_fts,
    get_item_by_name,
)


@dataclass
class MatchResult:
    item: ItemRecord | None
    confidence: float  # 0.0 - 1.0
    match_method: str  # "exact", "alias", "fts", "fuzzy"


def match_item(
    recognized_name: str,
    conn: sqlite3.Connection,
    recognized_props: dict[str, float] | None = None,
) -> MatchResult:
    """Match a recognized item name to a canonical item in the database.

    Tries in order:
    1. Exact name match
    2. Alias match
    3. FTS5 search + fuzzy scoring
    """
    if not recognized_name:
        return MatchResult(item=None, confidence=0.0, match_method="none")

    name = recognized_name.strip()

    # 1. Exact match
    exact = get_item_by_name(conn, name)
    if exact:
        return MatchResult(item=exact, confidence=1.0, match_method="exact")

    # 2. Alias match
    alias_match = search_items_by_alias(conn, name)
    if alias_match:
        return MatchResult(item=alias_match, confidence=0.95, match_method="alias")

    # 3. FTS5 search with fuzzy ranking
    # Escape FTS5 special characters
    fts_query = _escape_fts_query(name)
    if not fts_query:
        return MatchResult(item=None, confidence=0.0, match_method="none")

    candidates = search_items_fts(conn, fts_query, limit=20)
    if not candidates:
        # Try with individual words
        words = name.split()
        for word in words:
            if len(word) >= 3:
                candidates = search_items_fts(conn, _escape_fts_query(word), limit=20)
                if candidates:
                    break

    if not candidates:
        return MatchResult(item=None, confidence=0.0, match_method="none")

    # Score candidates by fuzzy string similarity
    scored = []
    for candidate in candidates:
        # Name similarity (primary)
        name_score = fuzz.token_sort_ratio(name.lower(), candidate.name.lower()) / 100.0

        # Base type similarity (secondary, if available)
        base_score = 0.0
        if candidate.base_type:
            base_score = fuzz.ratio(name.lower(), candidate.base_type.lower()) / 100.0

        # Combined score: name match is most important
        score = max(name_score, base_score * 0.8)
        scored.append((candidate, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    best_item, best_score = scored[0]

    if best_score >= 0.5:
        return MatchResult(
            item=best_item,
            confidence=best_score,
            match_method="fuzzy",
        )

    return MatchResult(item=None, confidence=0.0, match_method="none")


def _escape_fts_query(query: str) -> str:
    """Escape special FTS5 characters and build a valid query."""
    # Remove FTS5 operators and special chars
    cleaned = query.replace('"', "").replace("'", "").replace("*", "")
    cleaned = cleaned.replace("(", "").replace(")", "")
    cleaned = cleaned.replace("-", " ").replace("+", " ")

    words = [w.strip() for w in cleaned.split() if len(w.strip()) >= 2]
    if not words:
        return ""

    # Use OR for multiple words (more permissive matching)
    return " OR ".join(f'"{w}"' for w in words)
