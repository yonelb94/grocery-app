"""
telegram_service.py — sends grocery lists and receives edit commands via Telegram Bot API.

No extra library needed — uses httpx (already in requirements) to call the Bot API directly.
"""
import os
import httpx

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


def _bot_url(method: str) -> str:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    return TELEGRAM_API.format(token=token, method=method)


async def send_message(chat_id: str, text: str, parse_mode: str = "HTML") -> dict:
    """Send a plain message to a Telegram chat."""
    async with httpx.AsyncClient() as client:
        resp = await client.post(_bot_url("sendMessage"), json={
            "chat_id":    chat_id,
            "text":       text,
            "parse_mode": parse_mode,
        })
        return resp.json()


async def send_grocery_list(chat_id: str, grocery_list: dict):
    """
    Send the full grocery list to Telegram.
    Telegram has a 4096-char message limit — we chunk if needed.
    """
    header = _build_header(grocery_list)
    body   = _format_list_body(grocery_list["items"])
    full   = header + "\n\n" + body

    chunks = _chunk(full, limit=3800)
    async with httpx.AsyncClient() as client:
        for i, chunk in enumerate(chunks):
            prefix = f"<b>({i+1}/{len(chunks)})</b>\n" if len(chunks) > 1 else ""
            await client.post(_bot_url("sendMessage"), json={
                "chat_id":    chat_id,
                "text":       prefix + chunk,
                "parse_mode": "HTML",
            })

    # Send edit instructions as a follow-up message
    instructions = (
        "✏️ <b>Reply to edit your list:</b>\n"
        "• <code>remove milk</code>\n"
        "• <code>add oat milk, 1 gallon</code>\n"
        "• <code>change chicken to 3 lbs</code>\n"
        "• <code>confirm</code> when it looks good"
    )
    await send_message(chat_id, instructions)


async def set_webhook(webhook_url: str) -> dict:
    """Register the Telegram webhook URL. Call this once after deployment."""
    async with httpx.AsyncClient() as client:
        resp = await client.post(_bot_url("setWebhook"), json={"url": webhook_url})
        return resp.json()


async def delete_webhook() -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.post(_bot_url("deleteWebhook"))
        return resp.json()


# ── Formatting helpers ────────────────────────────────────────────────────────

def _build_header(grocery_list: dict) -> str:
    week   = grocery_list.get("week_label") or "This Week"
    meals  = grocery_list.get("meals_used", [])
    count  = len(grocery_list.get("items", []))
    meals_str = ", ".join(meals) if meals else "Staples only"
    return (
        f"🛒 <b>Grocery List — {week}</b>\n"
        f"📋 {count} items\n"
        f"🍽 {meals_str}"
    )


def _format_list_body(items: list[dict]) -> str:
    """Group items by category and format with Telegram HTML."""
    EMOJI = {
        "Produce":           "🥦",
        "Meat & Seafood":    "🥩",
        "Dairy & Eggs":      "🥛",
        "Bakery":            "🍞",
        "Frozen":            "🧊",
        "Pantry & Dry Goods":"🫙",
        "Beverages":         "🥤",
        "Snacks":            "🍿",
        "Household":         "🧹",
        "Personal Care":     "🪥",
        "Other":             "📦",
    }

    by_cat: dict[str, list[str]] = {}
    for item in items:
        cat   = item.get("category", "Other")
        qty   = item.get("quantity")
        unit  = item.get("unit") or ""
        name  = item.get("name", "")
        qty_s = f"{qty} {unit}".strip() if qty else ""
        label = f"{qty_s} {name}".strip() if qty_s else name
        by_cat.setdefault(cat, []).append(label)

    lines = []
    for cat, names in by_cat.items():
        emoji = EMOJI.get(cat, "📦")
        lines.append(f"\n{emoji} <b>{cat}</b>")
        for n in names:
            lines.append(f"  • {n}")

    return "\n".join(lines).strip()


def format_for_amazon(items: list[dict]) -> str:
    """Plain list for copy-pasting into Amazon Fresh."""
    lines = []
    for item in items:
        qty  = item.get("quantity")
        unit = item.get("unit") or ""
        name = item.get("name", "")
        qty_s = f"{qty} {unit}".strip() if qty else ""
        lines.append(f"{qty_s} {name}".strip() if qty_s else name)
    return "\n".join(lines)


def _chunk(text: str, limit: int = 3800) -> list[str]:
    """Split long text at newline boundaries to stay under Telegram's limit."""
    if len(text) <= limit:
        return [text]
    chunks, current = [], ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > limit:
            chunks.append(current.rstrip())
            current = line
        else:
            current += line
    if current.strip():
        chunks.append(current.rstrip())
    return chunks
