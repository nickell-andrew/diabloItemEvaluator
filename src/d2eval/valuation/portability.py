"""Inventory portability scoring."""

from __future__ import annotations

from d2eval.db.queries import ItemRecord


def portability_score(item: ItemRecord) -> str:
    """Compute a portability rating based on inventory space usage."""
    slots = item.inv_width * item.inv_height
    if item.max_stack > 1:
        # Stackable items are highly portable
        effective_slots = slots / item.max_stack
    else:
        effective_slots = slots

    if effective_slots <= 0.05:
        return "excellent"   # Stackable 1x1 items
    elif effective_slots <= 1:
        return "excellent"   # 1x1 non-stackable (rings, jewels, small charms)
    elif effective_slots <= 2:
        return "good"        # 1x2 or 2x1 items
    elif effective_slots <= 4:
        return "moderate"    # 2x2 items (helms, boots, gloves)
    elif effective_slots <= 6:
        return "bulky"       # 2x3 items (most armor, shields)
    else:
        return "cumbersome"  # 2x4 items (large weapons, bows)
