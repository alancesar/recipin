"""Persistência em SQLite: cada receita é guardada como um documento JSON."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_url TEXT NOT NULL UNIQUE,
    data TEXT NOT NULL CHECK (json_valid(data)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS recipes_created_at ON recipes (created_at DESC);
"""

SUMMARY_COLUMNS = """
    id,
    created_at,
    json_extract(data, '$.title')         AS title,
    json_extract(data, '$.category')      AS category,
    json_extract(data, '$.categories')    AS categories,
    json_extract(data, '$.image')         AS image,
    json_extract(data, '$.site_name')     AS site_name,
    json_extract(data, '$.host')          AS host,
    json_extract(data, '$.total_time')    AS total_time,
    json_extract(data, '$.yields')        AS yields,
    json_extract(data, '$.ratings')       AS rating,
    json_extract(data, '$.ratings_count') AS ratings_count
"""


def db_path() -> str:
    return os.environ.get("RECEITAS_DB", "receitas.db")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def get_connection() -> Iterator[sqlite3.Connection]:
    """Dependency do FastAPI: uma conexão por request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def _row_to_recipe(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "created_at": row["created_at"], "data": json.loads(row["data"])}


def insert_recipe(conn: sqlite3.Connection, source_url: str, data: dict) -> int:
    with conn:
        cur = conn.execute(
            "INSERT INTO recipes (source_url, data) VALUES (?, ?)",
            (source_url, json.dumps(data, ensure_ascii=False, default=str)),
        )
    return cur.lastrowid


def update_recipe(conn: sqlite3.Connection, recipe_id: int, data: dict) -> None:
    with conn:
        conn.execute(
            "UPDATE recipes SET data = ? WHERE id = ?",
            (json.dumps(data, ensure_ascii=False, default=str), recipe_id),
        )


def all_sources(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    return [(r["id"], r["source_url"]) for r in conn.execute("SELECT id, source_url FROM recipes")]


def get_recipe(conn: sqlite3.Connection, recipe_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, created_at, data FROM recipes WHERE id = ?", (recipe_id,)
    ).fetchone()
    return _row_to_recipe(row) if row else None


def get_by_url(conn: sqlite3.Connection, *urls: str) -> dict | None:
    placeholders = ",".join("?" * len(urls))
    row = conn.execute(
        f"SELECT id, created_at, data FROM recipes WHERE source_url IN ({placeholders})",
        urls,
    ).fetchone()
    return _row_to_recipe(row) if row else None


def list_recipes(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        f"SELECT {SUMMARY_COLUMNS} FROM recipes ORDER BY created_at DESC, id DESC"
    ).fetchall()
    return [dict(row) for row in rows]
