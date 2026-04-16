"""
list_builder.py — Pure logic for merging staples + scaled meal ingredients.

No external API calls — just math and deduplication.
"""
from __future__ import annotations


def build_grocery_list(
    staples:         list[dict],
    meal_ingredients: list[tuple[str, list[dict], float]],  # (meal_name, ingredients, scale_factor)
    in_stock_names:  set[str],
) -> list[dict]:
    """
    Produce a merged, deduplicated grocery list.

    Args:
        staples:          Raw staple rows from the DB.
        meal_ingredients: List of (meal_name, [ingredient_dicts], scale_factor).
                          scale_factor = (target_servings / original_servings) * days
        in_stock_names:   Lowercase ingredient names the user already has at home.

    Returns:
        List of dicts: {name, quantity, unit, category, source}
        Sorted by category, then name.
    """
    # Accumulator: key = normalized name, value = dict
    merged: dict[str, dict] = {}

    # ── 1. Add staples first ───────────────────────────────────────────────
    for s in staples:
        key = _normalize(s["name"])
        merged[key] = {
            "name":     s["name"],
            "quantity": s.get("quantity"),
            "unit":     s.get("unit"),
            "category": s.get("category", "Other"),
            "source":   "staple",
        }

    # ── 2. Scale and merge meal ingredients ────────────────────────────────
    for meal_name, ingredients, scale_factor in meal_ingredients:
        for ing in ingredients:
            key = _normalize(ing["name"])
            qty = ing.get("quantity")
            scaled_qty = round(qty * scale_factor, 2) if qty is not None else None

            if key in merged:
                existing = merged[key]
                # Merge quantities only if units match (or both are None)
                if _units_compatible(existing.get("unit"), ing.get("unit")) and scaled_qty is not None:
                    existing["quantity"] = round(
                        (existing.get("quantity") or 0) + scaled_qty, 2
                    )
                # If units don't match, keep existing entry and add a note
                # (edge case — e.g., "1 cup olive oil" + "2 tbsp olive oil" won't auto-sum)
                existing["source"] = "staple + meal" if existing["source"] == "staple" else existing["source"]
            else:
                merged[key] = {
                    "name":     ing["name"],
                    "quantity": scaled_qty,
                    "unit":     ing.get("unit"),
                    "category": ing.get("category", "Other"),
                    "source":   meal_name,
                }

    # ── 3. Remove in-stock pantry items ───────────────────────────────────
    final = {
        k: v for k, v in merged.items()
        if k not in in_stock_names
    }

    # ── 4. Sort by category, then name ────────────────────────────────────
    CATEGORY_ORDER = [
        "Produce", "Meat & Seafood", "Dairy & Eggs", "Bakery",
        "Frozen", "Pantry & Dry Goods", "Beverages", "Snacks",
        "Household", "Personal Care", "Other",
    ]

    def sort_key(item: dict) -> tuple:
        cat = item["category"]
        try:
            cat_rank = CATEGORY_ORDER.index(cat)
        except ValueError:
            cat_rank = len(CATEGORY_ORDER)
        return (cat_rank, item["name"].lower())

    return sorted(final.values(), key=sort_key)


def _normalize(name: str) -> str:
    """Lowercase + strip for deduplication key."""
    return name.lower().strip()


def _units_compatible(unit_a: str | None, unit_b: str | None) -> bool:
    """
    Returns True if both units are the same (or both absent),
    meaning we can safely sum the quantities.
    """
    if unit_a is None and unit_b is None:
        return True
    if unit_a is None or unit_b is None:
        return False
    return unit_a.lower().strip() == unit_b.lower().strip()
