from fastapi import APIRouter, HTTPException
from database import get_connection, rows_to_list, row_to_dict
from models import PantryItemCreate, PantryItemUpdate, PantryItem

router = APIRouter()


@router.get("/", response_model=list[PantryItem])
def list_pantry():
    """Return all pantry items, in-stock items first."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM pantry ORDER BY in_stock DESC, name"
    ).fetchall()
    conn.close()
    return rows_to_list(rows)


@router.post("/", response_model=PantryItem, status_code=201)
def add_pantry_item(item: PantryItemCreate):
    """
    Add an item to the pantry tracker.
    If the item name already exists, return the existing record.
    """
    conn = get_connection()
    existing = conn.execute(
        "SELECT * FROM pantry WHERE LOWER(name) = LOWER(?)", (item.name,)
    ).fetchone()
    if existing:
        conn.close()
        return row_to_dict(existing)

    cursor = conn.execute(
        "INSERT INTO pantry (name, in_stock) VALUES (?, ?)",
        (item.name, int(item.in_stock)),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM pantry WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    conn.close()
    return row_to_dict(row)


@router.put("/{item_id}", response_model=PantryItem)
def update_pantry_item(item_id: int, update: PantryItemUpdate):
    """Toggle in_stock status for a pantry item."""
    conn = get_connection()
    result = conn.execute(
        "UPDATE pantry SET in_stock = ?, updated_at = datetime('now') WHERE id = ?",
        (int(update.in_stock), item_id),
    )
    conn.commit()
    if result.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="Pantry item not found")
    row = conn.execute(
        "SELECT * FROM pantry WHERE id = ?", (item_id,)
    ).fetchone()
    conn.close()
    return row_to_dict(row)


@router.delete("/{item_id}", status_code=204)
def delete_pantry_item(item_id: int):
    """Remove a pantry item from tracking."""
    conn = get_connection()
    result = conn.execute("DELETE FROM pantry WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Pantry item not found")
