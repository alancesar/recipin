"""SQLite persistence.

Each recipe keeps the page it came from (``html``, gzip-compressed) as the source
of truth. The recipe JSON (``data``) and the search columns derived from it are a
cache of parsing that page, rebuilt by ``recipes-reparse``.

Recipes are a catalog shared by everyone, one row per URL. ``user_recipes`` says
which ones are in each person's library.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import secrets
import shutil
import sqlite3
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, NamedTuple

from .config import get_settings
from .normalize import author_item, category_items, fold, site_item
from .types import NamedCountItem, RecipeData, StoredRecipe, User

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_url TEXT NOT NULL UNIQUE,
    data TEXT NOT NULL CHECK (json_valid(data)),
    html BLOB,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS recipes_created_at ON recipes (created_at DESC);
-- issuer and subject identify the person at the OIDC provider. Both are NULL for
-- the local user, who owns the library while login is not configured.
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issuer TEXT,
    subject TEXT,
    name TEXT,
    email TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (issuer, subject),
    CHECK ((issuer IS NULL) = (subject IS NULL))
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_recipes (
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes (id) ON DELETE CASCADE,
    saved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    PRIMARY KEY (user_id, recipe_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS user_recipes_saved_at ON user_recipes (user_id, saved_at DESC);
"""

# Columns derived from the JSON and normalized for search. ``init_db`` creates
# and fills them in older databases; every insert/update rewrites them.
DERIVED_COLUMNS: dict[str, Callable[[RecipeData], str]] = {
    # [{"name": "Bebidas", "slug": "bebidas"}, ...]
    "categories": lambda data: json.dumps(category_items(data), ensure_ascii=False),
    # title without accents, lowercased, for LIKE searches
    "title_search": lambda data: fold(data.get("title") or ""),
    # {"name": ..., "slug": ...} or null
    "author": lambda data: json.dumps(author_item(data), ensure_ascii=False),
    "site": lambda data: json.dumps(site_item(data), ensure_ascii=False),
}

SUMMARY_COLUMNS = """
    id,
    saved_at                              AS created_at,
    categories,
    author,
    site,
    json_extract(data, '$.title')         AS title,
    json_extract(data, '$.image')         AS image,
    json_extract(data, '$.site_name')     AS site_name,
    json_extract(data, '$.host')          AS host,
    json_extract(data, '$.total_time')    AS total_time,
    json_extract(data, '$.yields')        AS yields,
    json_extract(data, '$.ratings')       AS rating,
    json_extract(data, '$.ratings_count') AS ratings_count
"""


# The recipes in the library of ``:user_id``.
LIBRARY = """
    recipes JOIN user_recipes
        ON user_recipes.recipe_id = recipes.id AND user_recipes.user_id = :user_id
"""

SESSION_LIFETIME = timedelta(days=30)

logger = logging.getLogger(__name__)

DOCKER_VOLUME_DIR = Path("/data")
LEGACY_VOLUME_DB_NAME = "recipes.db"
SQLITE_SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")


def db_path() -> str:
    return get_settings().db


def _prepare_db_file() -> None:
    """Ensures the database directory exists and migrates ``/data/recipes.db`` if needed."""
    raw = db_path()
    if raw == ":memory:" or raw.startswith("file:"):
        return
    target = Path(os.path.abspath(raw))
    target.parent.mkdir(parents=True, exist_ok=True)

    volume_dir = Path(os.path.abspath(DOCKER_VOLUME_DIR))
    legacy = volume_dir / LEGACY_VOLUME_DB_NAME
    if not target.exists() and target != legacy and target.is_relative_to(volume_dir) and legacy.is_file():
        # Move sidecars first so an interrupted move stays retryable on next startup.
        for suffix in (*SQLITE_SIDECAR_SUFFIXES, ""):
            src = Path(f"{legacy}{suffix}")
            if src.is_file():
                shutil.move(str(src), f"{target}{suffix}")
        logger.info("Moved existing database from %s to %s", legacy, target)


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_connection() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency: one connection per request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    _prepare_db_file()
    # sqlite3's own context manager only commits; ``closing`` also closes.
    with closing(connect()) as conn, conn:
        conn.executescript(SCHEMA)
        _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(recipes)")}
    if "html" not in existing:
        # Stays NULL until the page is downloaded again (recipes-refresh --missing-html).
        conn.execute("ALTER TABLE recipes ADD COLUMN html BLOB")
    for column in DERIVED_COLUMNS:
        if column not in existing:
            conn.execute(f"ALTER TABLE recipes ADD COLUMN {column} TEXT")
    missing = " OR ".join(f"{c} IS NULL" for c in DERIVED_COLUMNS)
    for row in conn.execute(f"SELECT id, data FROM recipes WHERE {missing}").fetchall():
        _write_derived(conn, row["id"], json.loads(row["data"]))
    if conn.execute("SELECT 1 FROM users").fetchone() is None:
        # Recipes saved before there were users belong to the local user.
        user_id = conn.execute("INSERT INTO users DEFAULT VALUES").lastrowid
        conn.execute(
            "INSERT INTO user_recipes (user_id, recipe_id, saved_at) SELECT ?, id, created_at FROM recipes",
            (user_id,),
        )


def _derived(data: RecipeData) -> dict[str, str]:
    return {column: derive(data) for column, derive in DERIVED_COLUMNS.items()}


def _write_derived(conn: sqlite3.Connection, recipe_id: int, data: RecipeData) -> None:
    values = _derived(data)
    assignments = ", ".join(f"{c} = :{c}" for c in values)
    conn.execute(f"UPDATE recipes SET {assignments} WHERE id = :id", {**values, "id": recipe_id})


def _compress(html: str) -> bytes:
    return gzip.compress(html.encode("utf-8"))


def _decompress(blob: bytes) -> str:
    return gzip.decompress(blob).decode("utf-8")


def _row_to_recipe(row: sqlite3.Row) -> StoredRecipe:
    return {"id": row["id"], "created_at": row["created_at"], "data": json.loads(row["data"])}


def _dump(data: RecipeData) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def insert_recipe(conn: sqlite3.Connection, source_url: str, data: RecipeData, html: str) -> int | None:
    """Saves a new recipe with the page it was parsed from.

    Returns its id, or ``None`` if ``source_url`` is already saved.
    """
    values: dict[str, str | bytes] = {
        "source_url": source_url,
        "data": _dump(data),
        "html": _compress(html),
        **_derived(data),
    }
    columns = ", ".join(values)
    placeholders = ", ".join(f":{c}" for c in values)
    try:
        with conn:
            cur = conn.execute(f"INSERT INTO recipes ({columns}) VALUES ({placeholders})", values)
    except sqlite3.IntegrityError as exc:
        if "recipes.source_url" in str(exc):
            return None
        raise
    if cur.lastrowid is None:
        raise RuntimeError("INSERT returned no row id")
    return cur.lastrowid


def update_recipe(
    conn: sqlite3.Connection, recipe_id: int, data: RecipeData, html: str | None = None
) -> None:
    """Replaces the recipe JSON and its derived columns; also the stored page if ``html`` is given."""
    with conn:
        conn.execute("UPDATE recipes SET data = ? WHERE id = ?", (_dump(data), recipe_id))
        if html is not None:
            conn.execute("UPDATE recipes SET html = ? WHERE id = ?", (_compress(html), recipe_id))
        _write_derived(conn, recipe_id, data)


class Source(NamedTuple):
    id: int
    url: str
    has_html: bool


def all_sources(conn: sqlite3.Connection) -> list[Source]:
    rows = conn.execute("SELECT id, source_url, html IS NOT NULL AS has_html FROM recipes ORDER BY id")
    return [Source(r["id"], r["source_url"], bool(r["has_html"])) for r in rows]


def get_html(conn: sqlite3.Connection, recipe_id: int) -> str | None:
    """The stored page of a recipe, or ``None`` if it has none (or doesn't exist)."""
    row = conn.execute("SELECT html FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    return _decompress(row["html"]) if row and row["html"] is not None else None


def get_recipe(conn: sqlite3.Connection, recipe_id: int) -> StoredRecipe | None:
    row = conn.execute("SELECT id, created_at, data FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    return _row_to_recipe(row) if row else None


def find_recipe(conn: sqlite3.Connection, url: str) -> int | None:
    """Id of the recipe imported from ``url``, by anyone."""
    row = conn.execute("SELECT id FROM recipes WHERE source_url = ?", (url,)).fetchone()
    return row["id"] if row else None


def save_to_library(conn: sqlite3.Connection, user_id: int, recipe_id: int) -> bool:
    """Puts a recipe in the user's library. Returns ``False`` if it was already there."""
    with conn:
        cur = conn.execute(
            "INSERT INTO user_recipes (user_id, recipe_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
            (user_id, recipe_id),
        )
    return cur.rowcount == 1


def get_library_recipe(conn: sqlite3.Connection, user_id: int, recipe_id: int) -> StoredRecipe | None:
    """A recipe, or ``None`` if it isn't in the user's library."""
    row = conn.execute(
        f"SELECT id, saved_at AS created_at, data FROM {LIBRARY} WHERE id = :id",
        {"user_id": user_id, "id": recipe_id},
    ).fetchone()
    return _row_to_recipe(row) if row else None


def _row_to_user(row: sqlite3.Row) -> User:
    return {"id": row["id"], "name": row["name"], "email": row["email"]}


def local_user(conn: sqlite3.Connection) -> User:
    """The user of an app without login. Created again if an account took over the first one."""
    query = "SELECT id, name, email FROM users WHERE subject IS NULL ORDER BY id LIMIT 1"
    row = conn.execute(query).fetchone()
    if row is None:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(query).fetchone()
            if row is None:
                conn.execute("INSERT INTO users DEFAULT VALUES")
                row = conn.execute(query).fetchone()
    return _row_to_user(row)


def login_user(
    conn: sqlite3.Connection, issuer: str, subject: str, name: str | None, email: str | None
) -> User:
    """The user with this identity, created on the first login.

    The very first account takes over the local user, and with it the library
    built before login was configured.
    """
    values = {"issuer": issuer, "subject": subject, "name": name, "email": email}
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM users WHERE subject IS NOT NULL").fetchone() is None:
            conn.execute(
                "UPDATE users SET issuer = :issuer, subject = :subject"
                " WHERE id = (SELECT MIN(id) FROM users WHERE subject IS NULL)",
                values,
            )
        conn.execute(
            "INSERT INTO users (issuer, subject, name, email) VALUES (:issuer, :subject, :name, :email)"
            " ON CONFLICT (issuer, subject) DO UPDATE SET name = excluded.name, email = excluded.email",
            values,
        )
        row = conn.execute(
            "SELECT id, name, email FROM users WHERE issuer = :issuer AND subject = :subject", values
        ).fetchone()
    return _row_to_user(row)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    """Opens a session and returns its token, of which only the hash is stored."""
    token = secrets.token_urlsafe(32)
    now = _now()
    with conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now.isoformat(),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (_hash_token(token), user_id, (now + SESSION_LIFETIME).isoformat()),
        )
    return token


def session_user(conn: sqlite3.Connection, token: str) -> User | None:
    row = conn.execute(
        "SELECT users.id, name, email FROM sessions JOIN users ON users.id = user_id"
        " WHERE token_hash = ? AND expires_at > ?",
        (_hash_token(token), _now().isoformat()),
    ).fetchone()
    return _row_to_user(row) if row else None


def delete_session(conn: sqlite3.Connection, token: str) -> None:
    with conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))


def _like_pattern(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_recipes(
    conn: sqlite3.Connection,
    user_id: int,
    *,
    category: str | None = None,
    q: str | None = None,
    author: str | None = None,
    site: str | None = None,
    limit: int | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    """Recipes in the user's library matching the filters, most recently saved first.

    Returns the total number of matches and the items, capped at ``limit`` if given.
    """
    where: list[str] = []
    params: dict[str, str | int] = {"user_id": user_id}
    if q and fold(q):
        # SQLite's LIKE only ignores case for ASCII, so both the column and the
        # term are normalized (no accents, lowercase) before comparing.
        where.append("title_search LIKE :q ESCAPE '\\'")
        params["q"] = _like_pattern(fold(q))
    if category:
        where.append(
            "EXISTS (SELECT 1 FROM json_each(recipes.categories)"
            " WHERE json_extract(value, '$.slug') = :category)"
        )
        params["category"] = category
    if author:
        where.append("json_extract(author, '$.slug') = :author")
        params["author"] = author
    if site:
        where.append("json_extract(site, '$.slug') = :site")
        params["site"] = site
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    total = conn.execute(f"SELECT COUNT(*) FROM {LIBRARY} {clause}", params).fetchone()[0]
    limit_clause = ""
    if limit is not None:
        limit_clause = "LIMIT :limit"
        params["limit"] = limit
    rows = conn.execute(
        f"SELECT {SUMMARY_COLUMNS} FROM {LIBRARY} {clause} ORDER BY saved_at DESC, id DESC {limit_clause}",
        params,
    ).fetchall()
    items = [
        {**dict(row), **{c: json.loads(row[c]) for c in ("categories", "author", "site")}} for row in rows
    ]
    return total, items


def list_categories(conn: sqlite3.Connection, user_id: int) -> list[NamedCountItem]:
    """Categories in the user's library, with their most common spelling and recipe count."""
    rows = conn.execute(
        "SELECT recipes.id, json_extract(value, '$.slug') AS slug, json_extract(value, '$.name') AS name"
        f" FROM {LIBRARY}, json_each(recipes.categories)",
        {"user_id": user_id},
    ).fetchall()
    names: dict[str, Counter[str]] = {}
    recipes: dict[str, set[int]] = {}
    for row in rows:
        names.setdefault(row["slug"], Counter())[row["name"]] += 1
        recipes.setdefault(row["slug"], set()).add(row["id"])
    return _ranked(names, {slug: len(ids) for slug, ids in recipes.items()})


def list_facet(
    conn: sqlite3.Connection, user_id: int, column: Literal["author", "site"]
) -> list[NamedCountItem]:
    """Distinct values of a ``{name, slug}`` column in the user's library, with recipe counts."""
    if column not in ("author", "site"):  # interpolated into SQL below
        raise ValueError(column)
    rows = conn.execute(
        f"SELECT json_extract({column}, '$.slug') AS slug, json_extract({column}, '$.name') AS name"
        f" FROM {LIBRARY} WHERE json_extract({column}, '$.slug') IS NOT NULL",
        {"user_id": user_id},
    ).fetchall()
    names: dict[str, Counter[str]] = {}
    for row in rows:
        names.setdefault(row["slug"], Counter())[row["name"]] += 1
    return _ranked(names, {slug: counter.total() for slug, counter in names.items()})


def _ranked(names: dict[str, Counter[str]], counts: dict[str, int]) -> list[NamedCountItem]:
    """One item per slug, named by its most common spelling; most frequent first, then by name."""
    items: list[NamedCountItem] = [
        {"name": names[slug].most_common(1)[0][0], "slug": slug, "count": count}
        for slug, count in counts.items()
    ]
    return sorted(items, key=lambda c: (-c["count"], c["name"].casefold()))
