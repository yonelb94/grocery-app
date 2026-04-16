import json
from fastapi import APIRouter, HTTPException
from database import get_connection, rows_to_list, row_to_dict
from models import RecipeParseRequest, MealSave, Meal
from services.openai_service import parse_recipe

router = APIRouter()


@router.post("/parse", response_model=MealSave)
async def parse_recipe_endpoint(request: RecipeParseRequest):
    """
    Parse a recipe from a URL or pasted text using OpenAI.
    Returns the extracted ingredients (not yet saved — call POST /recipes/save to store it).
    """
    if not request.source_url and not request.source_text:
        raise HTTPException(
            status_code=400,
            detail="Provide either source_url or source_text."
        )

    result = await parse_recipe(
        source_url=request.source_url,
        source_text=request.source_text,
        meal_name=request.meal_name,
        servings=request.servings,
    )
    return result


@router.post("/save", response_model=Meal, status_code=201)
def save_meal(meal: MealSave):
    """
    Save a parsed meal to the database for reuse in future weeks.
    """
    conn = get_connection()
    cursor = conn.execute(
        """INSERT INTO meals (name, source_url, source_text, servings, ingredients)
           VALUES (?, ?, ?, ?, ?)""",
        (
            meal.name,
            meal.source_url,
            meal.source_text,
            meal.servings,
            json.dumps([i.model_dump() for i in meal.ingredients]),
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM meals WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    conn.close()
    data = row_to_dict(row)
    data["ingredients"] = json.loads(data["ingredients"])
    return data


@router.get("/", response_model=list[Meal])
def list_meals():
    """Return all saved meals (your recipe library)."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM meals ORDER BY name"
    ).fetchall()
    conn.close()
    result = []
    for row in rows:
        d = dict(row)
        d["ingredients"] = json.loads(d["ingredients"])
        result.append(d)
    return result


@router.delete("/{meal_id}", status_code=204)
def delete_meal(meal_id: int):
    """Delete a saved meal from the library."""
    conn = get_connection()
    result = conn.execute("DELETE FROM meals WHERE id = ?", (meal_id,))
    conn.commit()
    conn.close()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Meal not found")
