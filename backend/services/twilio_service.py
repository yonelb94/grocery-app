"""
twilio_service.py — sends the grocery list via SMS using Twilio.
"""
import os
from twilio.rest import Client


def _get_client() -> Client:
    return Client(
        os.environ["TWILIO_ACCOUNT_SID"],
        os.environ["TWILIO_AUTH_TOKEN"],
    )


async def send_grocery_sms(phone_number: str, grocery_list: dict):
    """
    Send the grocery list as one or more SMS messages.
    Twilio has a 1600 character limit per message; we chunk if needed.
    """
    body = _format_list(grocery_list)
    chunks = _chunk_message(body, limit=1550)

    client = _get_client()
    from_number = os.environ["TWILIO_PHONE_NUMBER"]

    for i, chunk in enumerate(chunks):
        prefix = f"({i+1}/{len(chunks)}) " if len(chunks) > 1 else ""
        client.messages.create(
            body=prefix + chunk,
            from_=from_number,
            to=phone_number,
        )

    # Send instructions as final message
    instructions = (
        "📋 Reply to edit:\n"
        "• 'remove [item]'\n"
        "• 'add [item], [qty]'\n"
        "• 'change [item] to [qty]'\n"
        "• 'confirm' when ready"
    )
    client.messages.create(
        body=instructions,
        from_=from_number,
        to=phone_number,
    )


def _format_list(grocery_list: dict) -> str:
    """Format the grocery list dict into a readable SMS string."""
    items = grocery_list.get("items", [])
    week = grocery_list.get("week_label", "This Week")
    meals = grocery_list.get("meals_used", [])

    header = f"🛒 Grocery List — {week}"
    if meals:
        header += f"\nMeals: {', '.join(meals)}"
    header += f"\n({len(items)} items)\n"

    by_category: dict[str, list[str]] = {}
    for item in items:
        cat = item.get("category", "Other")
        qty = item.get("quantity")
        unit = item.get("unit", "")
        name = item.get("name", "")
        qty_str = f"{qty} {unit}".strip() if qty else ""
        label = f"{qty_str} {name}".strip() if qty_str else name
        by_category.setdefault(cat, []).append(label)

    lines = [header]
    for cat, names in by_category.items():
        lines.append(f"\n{cat}:")
        for n in names:
            lines.append(f"  • {n}")

    return "\n".join(lines)


def _chunk_message(text: str, limit: int = 1550) -> list[str]:
    """Split a long message into chunks at newline boundaries."""
    if len(text) <= limit:
        return [text]

    chunks = []
    current = ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > limit:
            chunks.append(current.rstrip())
            current = line
        else:
            current += line
    if current.strip():
        chunks.append(current.rstrip())
    return chunks
