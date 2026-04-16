import sqlite3
import json
import os

DB_PATH = os.getenv("DB_PATH", "grocery.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # enables dict-like access to rows
    conn.execute("PRAGMA journal_mode=WAL")  # better concurrency
    return conn


def init_db():
    """Create all tables if they don't exist. Safe to run on every startup."""
    conn = get_connection()
    cursor = conn.cursor()

    # Staples: items you buy every single week regardless of meals
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS staples (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            name      TEXT NOT NULL,
            quantity  REAL,
            unit      TEXT,
            category  TEXT DEFAULT 'Other',
            notes     TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # Pantry: items you currently have at home (skip from generated list when in stock)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pantry (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE,
            in_stock   INTEGER DEFAULT 0,  -- 0 = need to buy, 1 = have it
            updated_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # Saved meals: cached parsed recipes so you don't re-parse every week
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS meals (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            name         TEXT NOT NULL,
            source_url   TEXT,
            source_text  TEXT,
            servings     INTEGER DEFAULT 4,
            ingredients  TEXT NOT NULL DEFAULT '[]',  -- JSON array of {name, quantity, unit, category}
            created_at   TEXT DEFAULT (datetime('now'))
        )
    """)

    # Weekly grocery lists: one per generation run, stores the final merged list
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS grocery_lists (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            week_label  TEXT,
            meals_used  TEXT DEFAULT '[]',  -- JSON: list of meal names included
            items       TEXT NOT NULL DEFAULT '[]',  -- JSON: final merged ingredient list
            status      TEXT DEFAULT 'draft',  -- draft | sent | confirmed
            created_at  TEXT DEFAULT (datetime('now'))
        )
    """)

    # Settings: key-value store for app config (e.g. telegram_chat_id)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key        TEXT PRIMARY KEY,
            value      TEXT,
            updated_at TEXT DEFAULT (datetime('now'))
        )
    """)

    conn.commit()
    conn.close()
    print("Database initialized.")


def row_to_dict(row):
    """Convert a sqlite3.Row to a plain dict."""
    return dict(row) if row else None


def rows_to_list(rows):
    """Convert a list of sqlite3.Row objects to plain dicts."""
    return [dict(r) for r in rows]
