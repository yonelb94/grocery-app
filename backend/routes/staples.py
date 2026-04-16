from fastapi import APIRouter, HTTPException
from database import get_connection, rows_to_list, row_to_dict
from models import StapleCreate, StapleUpdate, Staple

router = APIRouter()


@router.get("/", response_model=list[Staple])
def list_staples():
    """Return all staples, sorted by category then name."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM staples ORDER BY category, name"
    ).fetchall()
    conn.close()
    return rows_to_list(rows)


@router.post("/", response_model=Staple, status_code=201)
def add_staple(item: StapleCreate):
    """Add a new staple to the weekly list."""
    conn = get_connection()
    cursor = conn.execute(
        """INSERT INTO staples (name, quantity, unit, category, notes)
           VALUES (?, ?, ?, ?, ?)""",
        (item.name, item.quantity, item.unit, item.category, item.notes),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM staples WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    conn.close()
    return row_to_dict(row)


@router.put("/{staple_id}", response_model=Staple)
def update_staple(staple_id: int, item: StapleUpdate):
    """Update one or more fields on a staple."""
    conn = get_connection()
    existing = conn.execute(
        "SELECT * FROM staples WHERE id = ?", (staple_id,)
    ).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Staple not found")

    updates = {k: v for k, v in item.model_dump().items() if v is not None}
    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(
            f"UPDATE staples SET {set_clause} WHERE id = ?",
            (*updates.values(), staple_id),
        )
        conn.commit()

    row = conn.execute(
        "SELECT * FROM staples WHERE id = ?", (staple_id,)
    ).fetchone()
    conn.close()
    return row_to_dict(row)


@router.delete("/{staple_id}", status_code=204)
def delete_staple(staple_id: int):
    """Remove a staple permanently."""
    conn = get_connection()
    result = conn.execute(
        "DELETE FROM staples WHERE id = ?", (staple_id,)
    )
    conn.commit()
    conn.close()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Staple not found")
