import json
from fastapi import APIRouter, HTTPException
from database import get_connection, row_to_dict, rows_to_list
from models import GenerateListRequest, GroceryList
from services.list_builder import build_grocery_list
from services.openai_service import parse_recipe
from services.telegram_service import send_grocery_list
import os

router = APIRouter()


@router.post("/generate", response_model=GroceryList, status_code=201)
async def generate_list(request: GenerateListRequest):
    """
    Core endpoint. Orchestrates:
      1. Parse any ad-hoc recipe URLs/text in the request
      2. Load saved meals from DB
      3. Scale ingredients to target servings/days
      4. Merge with staples, deduplicate, remove pantry in-stock items
      5. Save list to DB
      6. Optionally send SMS if phone_number provided
    """
    conn = get_connection()

    # ── Load staples ───────────────────────────────────────────────────────
    staple_rows = conn.execute("SELECT * FROM staples").fetchall()
    staples = [dict(r) for r in staple_rows]

    # ── Load pantry in-stock items ─────────────────────────────────────────
    pantry_rows = conn.execute(
        "SELECT name FROM pantry WHERE in_stock = 1"
    ).fetchall()
    in_stock_names = {r["name"].lower() for r in pantry_rows}

    # ── Resolve each meal selection → scaled ingredients ───────────────────
    all_meal_ingredients = []
    meal_names_used = []

    for selection in request.meals:
        if selection.meal_id:
            # Load from saved meal library
            row = conn.execute(
                "SELECT * FROM meals WHERE id = ?", (selection.meal_id,)
            ).fetchone()
            if not row:
                conn.close()
                raise HTTPException(
                    status_code=404,
                    detail=f"Meal ID {selection.meal_id} not found"
                )
            meal_data = dict(row)
            name = meal_data["name"]
            original_servings = meal_data["servings"]
            ingredients = json.loads(meal_data["ingredients"])
        else:
            # Ad-hoc — parse on the fly
            parsed = await parse_recipe(
                source_url=selection.source_url,
                source_text=selection.source_text,
                meal_name=selection.name,
                servings=selection.original_servings,
            )
            name = parsed.name or selection.name or "Unnamed Meal"
            original_servings = selection.original_servings
            ingredients = [i.model_dump() for i in parsed.ingredients]

        meal_names_used.append(name)
        scale_factor = (selection.target_servings / original_servings) * selection.days
        all_meal_ingredients.append((name, ingredients, scale_factor))

    conn.close()

    # ── Build merged, deduplicated list ────────────────────────────────────
    final_items = build_grocery_list(
        staples=staples,
        meal_ingredients=all_meal_ingredients,
        in_stock_names=in_stock_names,
    )

    # ── Save to DB ─────────────────────────────────────────────────────────
    conn = get_connection()
    cursor = conn.execute(
        """INSERT INTO grocery_lists (week_label, meals_used, items, status)
           VALUES (?, ?, ?, 'draft')""",
        (
            request.week_label,
            json.dumps(meal_names_used),
            json.dumps(final_items),
        ),
    )
    conn.commit()
    list_id = cursor.lastrowid
    row = conn.execute(
        "SELECT * FROM grocery_lists WHERE id = ?", (list_id,)
    ).fetchone()
    conn.close()

    result = _row_to_grocery_list(row)

    # ── Auto-send via Telegram if a chat ID is registered ────────────────
    chat_id = _get_telegram_chat_id()
    if chat_id:
        await send_grocery_list(chat_id, result)
        _update_list_status(list_id, "sent")
        result["status"] = "sent"

    return result


@router.get("/current", response_model=GroceryList)
def get_current_list():
    """Return the most recently generated grocery list."""
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM grocery_lists ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="No lists generated yet")
    return _row_to_grocery_list(row)


@router.get("/{list_id}", response_model=GroceryList)
def get_list(list_id: int):
    """Return a specific grocery list by ID."""
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM grocery_lists WHERE id = ?", (list_id,)
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="List not found")
    return _row_to_grocery_list(row)


@router.post("/{list_id}/send-telegram")
async def send_telegram_for_list(list_id: int):
    """Manually trigger a Telegram send for a specific list."""
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM grocery_lists WHERE id = ?", (list_id,)
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="List not found")

    chat_id = _get_telegram_chat_id()
    if not chat_id:
        raise HTTPException(
            status_code=400,
            detail="No Telegram chat ID found. Open Telegram and send /start to your bot first."
        )

    grocery_list = _row_to_grocery_list(row)
    await send_grocery_list(chat_id, grocery_list)
    _update_list_status(list_id, "sent")
    return {"message": "Sent via Telegram", "list_id": list_id}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _row_to_grocery_list(row) -> dict:
    d = dict(row)
    d["meals_used"] = json.loads(d["meals_used"])
    d["items"]      = json.loads(d["items"])
    return d


def _get_telegram_chat_id() -> str | None:
    conn = get_connection()
    row  = conn.execute(
        "SELECT value FROM settings WHERE key = 'telegram_chat_id'"
    ).fetchone()
    conn.close()
    return row["value"] if row else None


def _update_list_status(list_id: int, status: str):
    conn = get_connection()
    conn.execute(
        "UPDATE grocery_lists SET status = ? WHERE id = ?", (status, list_id)
    )
    conn.commit()
    conn.close()
