import json
import os
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import PlainTextResponse
from database import get_connection
from services.openai_service import interpret_sms_command

router = APIRouter()

# In-memory store for the "pending edit" state per phone number.
# Key: normalized phone number, Value: list_id currently being edited
_pending_edits: dict[str, int] = {}


@router.post("/webhook", response_class=PlainTextResponse)
async def sms_webhook(
    From: str = Form(...),
    Body: str = Form(...),
):
    """
    Twilio webhook — called when you text back after receiving the grocery list.

    Supported commands (interpreted by GPT, so natural language works):
      - "remove milk"
      - "add oat milk, 1 gallon"
      - "change chicken breast to 3 lbs"
      - "confirm" / "looks good" → mark list as confirmed, return Amazon-friendly format
      - "resend" → send the current list again
    """
    phone = From.strip()
    body  = Body.strip()

    # Find the most recent "sent" list to edit
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM grocery_lists WHERE status IN ('sent', 'draft') ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    conn.close()

    if not row:
        return "No active grocery list found. Generate one first via the app."

    list_id = row["id"]
    current_items = json.loads(row["items"])

    # Handle confirmation shortcut
    if body.lower() in ("confirm", "confirmed", "looks good", "good", "ok", "approved"):
        _mark_confirmed(list_id)
        amazon_text = _format_for_amazon(current_items)
        return f"✅ List confirmed! Here it is formatted for Amazon:\n\n{amazon_text}"

    # Handle resend shortcut
    if body.lower() in ("resend", "send again", "list"):
        return _format_list_for_sms(current_items)

    # Otherwise, interpret as an edit command via OpenAI
    updated_items = await interpret_sms_command(body, current_items)

    # Save the updated list back to DB
    conn = get_connection()
    conn.execute(
        "UPDATE grocery_lists SET items = ? WHERE id = ?",
        (json.dumps(updated_items), list_id),
    )
    conn.commit()
    conn.close()

    # Reply with the updated list
    reply = f"✅ Updated! Here's your revised list:\n\n{_format_list_for_sms(updated_items)}"
    reply += "\n\nText 'confirm' when ready or make more changes."
    return reply


@router.get("/format/{list_id}")
def get_amazon_format(list_id: int):
    """Return the grocery list formatted for easy copy-paste into Amazon Fresh."""
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM grocery_lists WHERE id = ?", (list_id,)
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="List not found")
    items = json.loads(row["items"])
    return {"amazon_text": _format_for_amazon(items), "items": items}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _format_list_for_sms(items: list[dict]) -> str:
    """Group items by category and format as readable SMS text."""
    by_category: dict[str, list[str]] = {}
    for item in items:
        cat = item.get("category", "Other")
        qty = item.get("quantity")
        unit = item.get("unit", "")
        name = item.get("name", "")
        qty_str = f"{qty} {unit}".strip() if qty else ""
        label = f"{qty_str} {name}".strip() if qty_str else name
        by_category.setdefault(cat, []).append(label)

    lines = []
    for cat, names in sorted(by_category.items()):
        lines.append(f"\n📦 {cat}")
        for n in names:
            lines.append(f"  • {n}")
    return "\n".join(lines).strip()


def _format_for_amazon(items: list[dict]) -> str:
    """Plain list format optimized for copying into Amazon Fresh search."""
    lines = []
    for item in items:
        qty = item.get("quantity")
        unit = item.get("unit", "")
        name = item.get("name", "")
        qty_str = f"{qty} {unit}".strip() if qty else ""
        line = f"{qty_str} {name}".strip() if qty_str else name
        lines.append(line)
    return "\n".join(lines)


def _mark_confirmed(list_id: int):
    conn = get_connection()
    conn.execute(
        "UPDATE grocery_lists SET status = 'confirmed' WHERE id = ?", (list_id,)
    )
    conn.commit()
    conn.close()
