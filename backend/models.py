from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum


# ── Shared ─────────────────────────────────────────────────────────────────

class Category(str, Enum):
    produce       = "Produce"
    meat          = "Meat & Seafood"
    dairy         = "Dairy & Eggs"
    bakery        = "Bakery"
    frozen        = "Frozen"
    pantry        = "Pantry & Dry Goods"
    beverages     = "Beverages"
    snacks        = "Snacks"
    household     = "Household"
    personal_care = "Personal Care"
    other         = "Other"


class Ingredient(BaseModel):
    name:     str
    quantity: Optional[float] = None
    unit:     Optional[str]   = None
    category: str             = "Other"


# ── Staples ─────────────────────────────────────────────────────────────────

class StapleCreate(BaseModel):
    name:     str
    quantity: Optional[float] = None
    unit:     Optional[str]   = None
    category: str             = "Other"
    notes:    Optional[str]   = None


class StapleUpdate(BaseModel):
    name:     Optional[str]   = None
    quantity: Optional[float] = None
    unit:     Optional[str]   = None
    category: Optional[str]   = None
    notes:    Optional[str]   = None


class Staple(StapleCreate):
    id:         int
    created_at: str


# ── Pantry ───────────────────────────────────────────────────────────────────

class PantryItemCreate(BaseModel):
    name:     str
    in_stock: bool = False


class PantryItemUpdate(BaseModel):
    in_stock: bool


class PantryItem(PantryItemCreate):
    id:         int
    updated_at: str


# ── Recipes / Meals ──────────────────────────────────────────────────────────

class RecipeParseRequest(BaseModel):
    source_url:  Optional[str] = None
    source_text: Optional[str] = None
    meal_name:   Optional[str] = None
    servings:    int           = Field(default=4, ge=1, description="Original servings in the recipe")


class MealSave(BaseModel):
    name:        str
    source_url:  Optional[str]        = None
    source_text: Optional[str]        = None
    servings:    int                  = 4
    ingredients: List[Ingredient]     = []


class Meal(MealSave):
    id:         int
    created_at: str


# ── List Generation ──────────────────────────────────────────────────────────

class MealSelection(BaseModel):
    meal_id:           Optional[int] = None   # use saved meal, OR provide ad-hoc below
    name:              Optional[str] = None
    source_url:        Optional[str] = None
    source_text:       Optional[str] = None
    original_servings: int           = 4
    target_servings:   int           = 2      # how many people you're cooking for
    days:              int           = 1      # how many days this meal covers


class GenerateListRequest(BaseModel):
    meals:      List[MealSelection]
    week_label: Optional[str] = None   # e.g. "Week of Apr 8"


class GroceryListItem(Ingredient):
    source: str = "staple"   # "staple" | meal name


class GroceryList(BaseModel):
    id:         int
    week_label: Optional[str]
    meals_used: List[str]
    items:      List[GroceryListItem]
    status:     str
    created_at: str


# ── SMS ──────────────────────────────────────────────────────────────────────

class SMSSendRequest(BaseModel):
    list_id:      int
    phone_number: str


class SMSWebhookPayload(BaseModel):
    """Twilio sends form data; FastAPI parses this from Form fields — see route."""
    From: str
    Body: str
