"""
OpenAI service — handles all GPT calls:
  1. parse_recipe()         — extracts & scales ingredients from a URL or raw text
  2. interpret_sms_command() — interprets "remove milk", "add oat milk" etc.
"""
import json
import os
from openai import AsyncOpenAI
from models import MealSave, Ingredient

# Attempt to use recipe-scrapers for structured URL parsing before calling GPT
try:
    from recipe_scrapers import scrape_me
    HAS_SCRAPER = True
except ImportError:
    HAS_SCRAPER = False

client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

INGREDIENT_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "name":     {"type": "string"},
            "quantity": {"type": ["number", "null"]},
            "unit":     {"type": ["string", "null"]},
            "category": {
                "type": "string",
                "enum": [
                    "Produce", "Meat & Seafood", "Dairy & Eggs",
                    "Bakery", "Frozen", "Pantry & Dry Goods",
                    "Beverages", "Snacks", "Household", "Personal Care", "Other"
                ]
            }
        },
        "required": ["name", "category"]
    }
}


async def parse_recipe(
    source_url:  str | None,
    source_text: str | None,
    meal_name:   str | None,
    servings:    int,
) -> MealSave:
    """
    Parse a recipe from a URL or pasted text.
    Returns a MealSave with extracted ingredients at the original serving size.
    Scaling is done separately in list_builder.py.
    """
    recipe_text = source_text or ""
    detected_name = meal_name or "Unnamed Meal"
    detected_servings = servings

    # ── Step 1: Try structured scraper for known recipe sites ──────────────
    if source_url and HAS_SCRAPER:
        try:
            scraper = scrape_me(source_url)
            recipe_text = (
                f"Recipe: {scraper.title()}\n"
                f"Servings: {scraper.yields()}\n"
                f"Ingredients:\n" + "\n".join(scraper.ingredients())
            )
            detected_name = meal_name or scraper.title()
            # Try to parse yield number (e.g. "4 servings" → 4)
            yield_str = str(scraper.yields() or servings)
            nums = [int(s) for s in yield_str.split() if s.isdigit()]
            if nums:
                detected_servings = nums[0]
        except Exception:
            # Scraper failed — fall through to GPT with raw URL content
            pass

    # ── Step 2: If we still only have a URL, fetch the page text via GPT ──
    if source_url and not recipe_text:
        recipe_text = f"Recipe URL: {source_url}\n(Please extract ingredients from this URL if you can infer them, or note that you cannot.)"

    # ── Step 3: GPT extracts structured ingredients ────────────────────────
    prompt = f"""
You are a recipe ingredient extractor. Given the recipe below, extract EVERY ingredient
and return them as a JSON array matching the schema provided.

Rules:
- Use the original quantity as written in the recipe (do NOT scale yet).
- Assign the most specific grocery category to each ingredient.
- Normalize units (tbsp → tablespoon, tsp → teaspoon, oz → oz, lbs → lbs, etc.).
- If quantity is not specified, set it to null.
- Combine duplicate ingredients into one entry.

Recipe (serves {detected_servings}):
{recipe_text}
"""

    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.1,
    )

    raw = response.choices[0].message.content
    data = json.loads(raw)

    # GPT sometimes returns {"ingredients": [...]} or just [...]
    if isinstance(data, dict):
        ingredients_raw = data.get("ingredients", data.get("items", list(data.values())[0]))
    else:
        ingredients_raw = data

    ingredients = [Ingredient(**i) for i in ingredients_raw]

    return MealSave(
        name=detected_name,
        source_url=source_url,
        source_text=source_text,
        servings=detected_servings,
        ingredients=ingredients,
    )


async def interpret_sms_command(
    command: str,
    current_items: list[dict],
) -> list[dict]:
    """
    Interpret a natural-language SMS command and return the updated item list.

    Examples:
      "remove milk"             → removes any milk entry
      "add oat milk, 1 gallon"  → adds oat milk 1 gallon to Beverages
      "change chicken to 3 lbs" → updates chicken quantity
    """
    prompt = f"""
You are managing a grocery list. Apply the user's instruction to the list below and return
the COMPLETE updated list as a JSON array. Use the same structure as the input.

User instruction: "{command}"

Current list:
{json.dumps(current_items, indent=2)}

Return ONLY the updated JSON array. No explanation.
"""

    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.1,
    )

    raw = response.choices[0].message.content
    data = json.loads(raw)

    # Handle wrapped response
    if isinstance(data, dict):
        updated = data.get("items", data.get("grocery_list", list(data.values())[0]))
    else:
        updated = data

    return updated
