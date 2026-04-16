"""
telegram.py — handles the Telegram Bot webhook and outbound setup.

Two responsibilities:
  1. POST /telegram/webhook  — receives all incoming Telegram messages
  2. POST /telegram/setup    — registers the webhook URL with Telegram (call once after deploy)
  3. GET  /telegram/chat-id  — returns the stored chat ID so you can verify setup
"""
import json
import os
from fastapi import APIRouter, Request, HTTPException
from database import get_connection, row_to_dict
from services.openai_service import interpret_sms_command
from services.telegram_service import send_message, send_grocery_list, set_webhook, format_for_amazon

router = APIRouter()


@router.post("/webhook")
async def telegram_webhook(request: Request):
    """
    Telegram calls this endpoint every time you send a message to the bot.
    Handles:
      /start        — saves your chat ID so the bot knows where to send lists
      confirm       — marks list confirmed, sends Amazon-formatted version
      resend / list — resends the current list
      anything else — treated as an edit command (OpenAI interprets it)
    """
    data = await request.json()

    # Extract the message (could be a regular message or edited message)
    message = data.get("message") or data.get("edited_message")
    if not message:
        return {"ok": True}  # ignore non-message updates (e.g. channel posts)

    chat_id = str(message["chat"]["id"])
    text    = (message.get("text") or "").strip()

    if not text:
        return {"ok": True}

    # ── /start — save chat ID and greet ───────────────────────────────────
    if text.lower() in ("/start", "/start@" + _bot_username()):
        _save_chat_id(chat_id)
        await send_message(chat_id, (
            "👋 Hey Yonel! Your Grocery Planner bot is connected.\n\n"
            "When you generate a grocery list from the app, I'll send it here. "
            "You can reply to edit it and type <code>confirm</code> when it's ready.\n\n"
            "✅ Setup complete!"
        ))
        return {"ok": True}

    # ── Ensure we have a valid list to work with ──────────────────────────
    conn = get_connection()
    row  = conn.execute(
        "SELECT * FROM grocery_lists WHERE status IN ('sent', 'draft') ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    conn.close()

    if not row:
        await send_message(chat_id, "No active grocery list found. Generate one from the app first!")
        return {"ok": True}

    list_id       = row["id"]
    current_items = json.loads(row["items"])

    # ── confirm ───────────────────────────────────────────────────────────
    if text.lower() in ("confirm", "confirmed", "looks good", "good", "ok", "approved", "✅"):
        _mark_confirmed(list_id)
        amazon_text = format_for_amazon(current_items)
        await send_message(chat_id, (
            "✅ <b>List confirmed!</b>\n\n"
            "Here it is formatted for Amazon Fresh — copy and search each item:\n\n"
            f"<pre>{amazon_text}</pre>"
        ))
        return {"ok": True}

    # ── resend ────────────────────────────────────────────────────────────
    if text.lower() in ("resend", "send again", "list", "/list"):
        grocery_list = _row_to_list(row)
        await send_grocery_list(chat_id, grocery_list)
        return {"ok": True}

    # ── edit command (OpenAI interprets it) ───────────────────────────────
    updated_items = await interpret_sms_command(text, current_items)

    # Save the updated list
    conn = get_connection()
    conn.execute(
        "UPDATE grocery_lists SET items = ? WHERE id = ?",
        (json.dumps(updated_items), list_id),
    )
    conn.commit()
    conn.close()

    # Send the updated list back
    updated_list = _row_to_list(row)
    updated_list["items"] = updated_items
    from services.telegram_service import _format_list_body
    body = _format_list_body(updated_items)

    await send_message(chat_id, (
        f"✅ <b>Updated!</b> Here's your revised list:\n\n{body}\n\n"
        f"Reply with more changes or type <code>confirm</code> when ready."
    ))
    return {"ok": True}


@router.post("/setup")
async def setup_webhook(request: Request):
    """
    Call this once after deploying to Railway to register the webhook URL.
    Railway URL is detected automatically from the request, or pass ?url=... to override.
    """
    params     = dict(request.query_params)
    custom_url = params.get("url")
    base_url   = custom_url or str(request.base_url).rstrip("/")
    webhook_url = f"{base_url}/telegram/webhook"

    result = await set_webhook(webhook_url)
    if result.get("ok"):
        return {"message": f"Webhook set to: {webhook_url}", "telegram": result}
    raise HTTPException(status_code=400, detail=f"Telegram error: {result}")


@router.get("/chat-id")
def get_chat_id():
    """Returns the stored Telegram chat ID — useful for verifying setup."""
    conn = get_connection()
    row  = conn.execute(
        "SELECT value FROM settings WHERE key = 'telegram_chat_id'"
    ).fetchone()
    conn.close()
    if not row:
        return {"chat_id": None, "message": "Not set yet — send /start to the bot first"}
    return {"chat_id": row["value"], "message": "Ready"}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _save_chat_id(chat_id: str):
    conn = get_connection()
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('telegram_chat_id', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (chat_id,),
    )
    conn.commit()
    conn.close()


def _mark_confirmed(list_id: int):
    conn = get_connection()
    conn.execute(
        "UPDATE grocery_lists SET status = 'confirmed' WHERE id = ?", (list_id,)
    )
    conn.commit()
    conn.close()


def _row_to_list(row) -> dict:
    d = dict(row)
    d["meals_used"] = json.loads(d["meals_used"])
    d["items"]      = json.loads(d["items"])
    return d


def _bot_username() -> str:
    """Returns the bot username if set (optional, for command disambiguation in groups)."""
    return os.getenv("TELEGRAM_BOT_USERNAME", "")
