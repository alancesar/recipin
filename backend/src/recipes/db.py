"""Persistence, in SQLite or Postgres (see ``engine.py``).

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
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, NamedTuple

from .config import get_settings
from .engine import Connection, PostgresConnection, Row, SqliteConnection
from .normalize import author_item, category_items, fold, site_item
from .types import NamedCountItem, RecipeData, StoredRecipe, User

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
    data ->> 'title'         AS title,
    data ->> 'image'         AS image,
    data ->> 'site_name'     AS site_name,
    data ->> 'host'          AS host,
    data ->> 'total_time'    AS total_time,
    data ->> 'yields'        AS yields,
    data ->> 'ratings'       AS rating,
    data ->> 'ratings_count' AS ratings_count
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


def connect() -> Connection:
    url = get_settings().database_url
    return PostgresConnection(url.get_secret_value()) if url else SqliteConnection(db_path())


def get_connection() -> Iterator[Connection]:
    """FastAPI dependency: one connection per request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    if get_settings().database_url is None:
        _prepare_db_file()
    with closing(connect()) as conn:
        conn.create_schema()
        with conn.transaction(exclusive=True):
            if isinstance(conn, SqliteConnection):
                _migrate_sqlite(conn)
            _create_first_user(conn)


def _migrate_sqlite(conn: SqliteConnection) -> None:
    """Updates databases from before the current columns. For Postgres, see ``POSTGRES_SCHEMA``."""
    if "picture" not in conn.columns("users"):
        conn.execute("ALTER TABLE users ADD COLUMN picture TEXT")
    existing = conn.columns("recipes")
    if "html" not in existing:
        # Stays NULL until the page is downloaded again (recipes-refresh --missing-html).
        conn.execute("ALTER TABLE recipes ADD COLUMN html BLOB")
    for column in DERIVED_COLUMNS:
        if column not in existing:
            conn.execute(f"ALTER TABLE recipes ADD COLUMN {column} TEXT")
    missing = " OR ".join(f"{c} IS NULL" for c in DERIVED_COLUMNS)
    for row in conn.execute(f"SELECT id, data FROM recipes WHERE {missing}").fetchall():
        _write_derived(conn, row["id"], json.loads(row["data"]))


def _create_first_user(conn: Connection) -> None:
    if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None:
        # Recipes saved before there were users belong to the local user.
        user_id = conn.execute("INSERT INTO users DEFAULT VALUES RETURNING id").fetchone()["id"]
        conn.execute(
            "INSERT INTO user_recipes (user_id, recipe_id, saved_at)"
            " SELECT :user_id, id, created_at FROM recipes",
            {"user_id": user_id},
        )


def _derived(data: RecipeData) -> dict[str, str]:
    return {column: derive(data) for column, derive in DERIVED_COLUMNS.items()}


def _write_derived(conn: Connection, recipe_id: int, data: RecipeData) -> None:
    values = _derived(data)
    assignments = ", ".join(f"{c} = :{c}" for c in values)
    conn.execute(f"UPDATE recipes SET {assignments} WHERE id = :id", {**values, "id": recipe_id})


def _compress(html: str) -> bytes:
    return gzip.compress(html.encode("utf-8"))


def _decompress(blob: bytes) -> str:
    return gzip.decompress(blob).decode("utf-8")


def _row_to_recipe(row: Row) -> StoredRecipe:
    return {"id": row["id"], "created_at": row["created_at"], "data": json.loads(row["data"])}


def _without_nul(value: Any) -> Any:
    """Drops NUL characters, which a page's JSON can escape and Postgres can't store."""
    if isinstance(value, str):
        return value.replace("\0", "")
    if isinstance(value, list):
        return [_without_nul(item) for item in value]
    if isinstance(value, dict):
        return {key: _without_nul(item) for key, item in value.items()}
    return value


def _dump(data: RecipeData) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def insert_recipe(conn: Connection, source_url: str, data: RecipeData, html: str) -> int | None:
    """Saves a new recipe with the page it was parsed from.

    Returns its id, or ``None`` if ``source_url`` is already saved.
    """
    data = _without_nul(data)
    values: dict[str, str | bytes] = {
        "source_url": source_url,
        "data": _dump(data),
        "html": _compress(html),
        **_derived(data),
    }
    columns = ", ".join(values)
    placeholders = ", ".join(f":{c}" for c in values)
    with conn.transaction():
        row = conn.execute(
            f"INSERT INTO recipes ({columns}) VALUES ({placeholders})"
            " ON CONFLICT (source_url) DO NOTHING RETURNING id",
            values,
        ).fetchone()
    return row["id"] if row else None


def update_recipe(conn: Connection, recipe_id: int, data: RecipeData, html: str | None = None) -> None:
    """Replaces the recipe JSON and its derived columns; also the stored page if ``html`` is given."""
    data = _without_nul(data)
    with conn.transaction():
        conn.execute("UPDATE recipes SET data = :data WHERE id = :id", {"data": _dump(data), "id": recipe_id})
        if html is not None:
            conn.execute(
                "UPDATE recipes SET html = :html WHERE id = :id", {"html": _compress(html), "id": recipe_id}
            )
        _write_derived(conn, recipe_id, data)


class Source(NamedTuple):
    id: int
    url: str
    has_html: bool


def all_sources(conn: Connection) -> list[Source]:
    rows = conn.execute(
        "SELECT id, source_url, html IS NOT NULL AS has_html FROM recipes ORDER BY id"
    ).fetchall()
    return [Source(r["id"], r["source_url"], bool(r["has_html"])) for r in rows]


def get_html(conn: Connection, recipe_id: int) -> str | None:
    """The stored page of a recipe, or ``None`` if it has none (or doesn't exist)."""
    row = conn.execute("SELECT html FROM recipes WHERE id = :id", {"id": recipe_id}).fetchone()
    return _decompress(row["html"]) if row and row["html"] is not None else None


def get_recipe(conn: Connection, recipe_id: int) -> StoredRecipe | None:
    row = conn.execute(
        "SELECT id, created_at, data FROM recipes WHERE id = :id", {"id": recipe_id}
    ).fetchone()
    return _row_to_recipe(row) if row else None


def find_recipe(conn: Connection, url: str) -> int | None:
    """Id of the recipe imported from ``url``, by anyone."""
    row = conn.execute("SELECT id FROM recipes WHERE source_url = :url", {"url": url}).fetchone()
    return row["id"] if row else None


def save_to_library(conn: Connection, user_id: int, recipe_id: int) -> bool:
    """Puts a recipe in the user's library. Returns ``False`` if it was already there."""
    with conn.transaction():
        cur = conn.execute(
            "INSERT INTO user_recipes (user_id, recipe_id) VALUES (:user_id, :recipe_id)"
            " ON CONFLICT DO NOTHING",
            {"user_id": user_id, "recipe_id": recipe_id},
        )
    return cur.rowcount == 1


def remove_from_library(conn: Connection, user_id: int, recipe_id: int) -> bool:
    """Takes a recipe out of the user's library. It stays in the catalog, for whoever else
    saved it and to be reused if it is imported again. Returns ``False`` if it wasn't there."""
    with conn.transaction():
        cur = conn.execute(
            "DELETE FROM user_recipes WHERE user_id = :user_id AND recipe_id = :recipe_id",
            {"user_id": user_id, "recipe_id": recipe_id},
        )
    return cur.rowcount == 1


def get_library_recipe(conn: Connection, user_id: int, recipe_id: int) -> StoredRecipe | None:
    """A recipe, or ``None`` if it isn't in the user's library."""
    row = conn.execute(
        f"SELECT id, saved_at AS created_at, data FROM {LIBRARY} WHERE id = :id",
        {"user_id": user_id, "id": recipe_id},
    ).fetchone()
    return _row_to_recipe(row) if row else None


def _row_to_user(row: Row) -> User:
    return {"id": row["id"], "name": row["name"], "email": row["email"], "picture": row["picture"]}


def local_user(conn: Connection) -> User:
    """The user of an app without login. Created again if an account took over the first one."""
    query = "SELECT id, name, email, picture FROM users WHERE subject IS NULL ORDER BY id LIMIT 1"
    row = conn.execute(query).fetchone()
    if row is None:
        with conn.transaction(exclusive=True):
            row = conn.execute(query).fetchone()
            if row is None:
                conn.execute("INSERT INTO users DEFAULT VALUES")
                row = conn.execute(query).fetchone()
    return _row_to_user(row)


def rename_user(conn: Connection, user_id: int, name: str) -> None:
    with conn.transaction():
        conn.execute("UPDATE users SET name = :name WHERE id = :id", {"name": name, "id": user_id})


def login_user(
    conn: Connection,
    issuer: str,
    subject: str,
    name: str | None,
    email: str | None,
    picture: str | None = None,
) -> User:
    """The user with this identity, created on the first login.

    The very first account takes over the local user, and with it the library
    built before login was configured.
    """
    values = {"issuer": issuer, "subject": subject, "name": name, "email": email, "picture": picture}
    with conn.transaction(exclusive=True):
        if conn.execute("SELECT 1 FROM users WHERE subject IS NOT NULL").fetchone() is None:
            conn.execute(
                "UPDATE users SET issuer = :issuer, subject = :subject"
                " WHERE id = (SELECT MIN(id) FROM users WHERE subject IS NULL)",
                values,
            )
        conn.execute(
            "INSERT INTO users (issuer, subject, name, email, picture)"
            " VALUES (:issuer, :subject, :name, :email, :picture)"
            " ON CONFLICT (issuer, subject) DO UPDATE"
            " SET name = excluded.name, email = excluded.email, picture = excluded.picture",
            values,
        )
        row = conn.execute(
            "SELECT id, name, email, picture FROM users WHERE issuer = :issuer AND subject = :subject", values
        ).fetchone()
    return _row_to_user(row)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_session(conn: Connection, user_id: int) -> str:
    """Opens a session and returns its token, of which only the hash is stored."""
    token = secrets.token_urlsafe(32)
    now = _now()
    with conn.transaction():
        conn.execute("DELETE FROM sessions WHERE expires_at <= :now", {"now": now.isoformat()})
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at)"
            " VALUES (:token_hash, :user_id, :expires_at)",
            {
                "token_hash": _hash_token(token),
                "user_id": user_id,
                "expires_at": (now + SESSION_LIFETIME).isoformat(),
            },
        )
    return token


def session_user(conn: Connection, token: str) -> User | None:
    row = conn.execute(
        "SELECT users.id, name, email, picture FROM sessions JOIN users ON users.id = user_id"
        " WHERE token_hash = :token_hash AND expires_at > :now",
        {"token_hash": _hash_token(token), "now": _now().isoformat()},
    ).fetchone()
    return _row_to_user(row) if row else None


def delete_session(conn: Connection, token: str) -> None:
    with conn.transaction():
        conn.execute(
            "DELETE FROM sessions WHERE token_hash = :token_hash", {"token_hash": _hash_token(token)}
        )


def _like_pattern(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_recipes(
    conn: Connection,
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
        # LIKE treats case and accents differently in each database, so both the column and the
        # term are normalized (no accents, lowercase) before comparing.
        where.append("title_search LIKE :q ESCAPE '\\'")
        params["q"] = _like_pattern(fold(q))
    if category:
        where.append(f"EXISTS (SELECT 1 FROM {conn.each_category} WHERE item.value ->> 'slug' = :category)")
        params["category"] = category
    if author:
        where.append("author ->> 'slug' = :author")
        params["author"] = author
    if site:
        where.append("site ->> 'slug' = :site")
        params["site"] = site
    clause = f"WHERE {' AND '.join(where)}" if where else ""
    total = conn.execute(f"SELECT COUNT(*) AS total FROM {LIBRARY} {clause}", params).fetchone()["total"]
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


def list_categories(conn: Connection, user_id: int) -> list[NamedCountItem]:
    """Categories in the user's library, with their most common spelling and recipe count."""
    rows = conn.execute(
        "SELECT recipes.id, item.value ->> 'slug' AS slug, item.value ->> 'name' AS name"
        f" FROM {LIBRARY}, {conn.each_category}",
        {"user_id": user_id},
    ).fetchall()
    names: dict[str, Counter[str]] = {}
    recipes: dict[str, set[int]] = {}
    for row in rows:
        names.setdefault(row["slug"], Counter())[row["name"]] += 1
        recipes.setdefault(row["slug"], set()).add(row["id"])
    return _ranked(names, {slug: len(ids) for slug, ids in recipes.items()})


def list_facet(conn: Connection, user_id: int, column: Literal["author", "site"]) -> list[NamedCountItem]:
    """Distinct values of a ``{name, slug}`` column in the user's library, with recipe counts."""
    if column not in ("author", "site"):  # interpolated into SQL below
        raise ValueError(column)
    rows = conn.execute(
        f"SELECT {column} ->> 'slug' AS slug, {column} ->> 'name' AS name"
        f" FROM {LIBRARY} WHERE {column} ->> 'slug' IS NOT NULL",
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
