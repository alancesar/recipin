"""SQLite layer: migrations and connection handling."""

import json
import sqlite3

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from recipes import db
from recipes.app import app
from recipes.config import Settings
from recipes.engine import Connection

from conftest import PAGE, URL, sqlite_only


@sqlite_only
def test_migrates_old_database(tmp_path, use_db, sample):
    """Databases created before the derived columns get them, filled in."""
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        "CREATE TABLE recipes (id INTEGER PRIMARY KEY AUTOINCREMENT, source_url TEXT NOT NULL UNIQUE,"
        " data TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')));"
    )
    old.execute(
        "INSERT INTO recipes (source_url, data) VALUES (?, ?)",
        (URL, json.dumps(dict(sample, category="Carnes,Carnes"))),
    )
    old.commit()
    old.close()

    use_db(path)
    with TestClient(app) as c:
        assert c.get("/api/recipes", params={"category": "carnes"}).json()["count"] == 1
        saved = c.get("/api/recipes").json()["items"][0]["created_at"]
    conn = db.connect()
    try:
        # saved before pages were stored: no page until recipes-refresh --missing-html
        assert db.all_sources(conn) == [db.Source(1, URL, has_html=False)]
        assert db.get_html(conn, 1) is None
        # went to the local user's library with its original date
        assert db.get_recipe(conn, 1)["created_at"] == saved
    finally:
        conn.close()


def test_init_db_closes_its_connection(tmp_path, monkeypatch, use_db):
    use_db(tmp_path / "test.db")
    opened: list[Connection] = []
    real_connect = db.connect

    def tracking_connect():
        conn = real_connect()
        opened.append(conn)
        return conn

    monkeypatch.setattr(db, "connect", tracking_connect)
    db.init_db()
    assert opened
    for conn in opened:
        with pytest.raises((sqlite3.ProgrammingError, psycopg.OperationalError)):
            conn.execute("SELECT 1")


def test_insert_returns_none_for_a_saved_url(tmp_path, use_db, sample):
    use_db(tmp_path / "test.db")
    db.init_db()
    conn = db.connect()
    try:
        assert db.insert_recipe(conn, URL, sample, PAGE) is not None
        assert db.insert_recipe(conn, URL, sample, PAGE) is None
    finally:
        conn.close()


def test_list_facet_rejects_other_columns(tmp_path, use_db):
    use_db(tmp_path / "test.db")
    db.init_db()
    conn = db.connect()
    try:
        with pytest.raises(ValueError):
            db.list_facet(conn, 1, "data; DROP TABLE recipes")  # type: ignore[arg-type]
    finally:
        conn.close()


@pytest.fixture
def conn(tmp_path, use_db):
    use_db(tmp_path / "test.db")
    db.init_db()
    conn = db.connect()
    yield conn
    conn.close()


def test_page_is_stored_compressed(conn, sample):
    html = "<html>" + "receita com acentuação " * 1000 + "</html>"
    recipe_id = db.insert_recipe(conn, URL, sample, html)
    assert db.get_html(conn, recipe_id) == html
    blob = conn.execute("SELECT html FROM recipes WHERE id = :id", {"id": recipe_id}).fetchone()["html"]
    assert len(blob) < len(html) / 10
    assert db.all_sources(conn) == [db.Source(recipe_id, URL, has_html=True)]


def test_drops_nul_characters(conn, sample):
    """Postgres can't store them, neither in text nor in JSON."""
    recipe_id = db.insert_recipe(conn, URL, dict(sample, title="Bo\0lo", ingredients=["1\0 ovo"]), PAGE)
    data = db.get_recipe(conn, recipe_id)["data"]
    assert (data["title"], data["ingredients"]) == ("Bolo", ["1 ovo"])


def test_update_keeps_the_page_unless_given(conn, sample):
    recipe_id = db.insert_recipe(conn, URL, sample, PAGE)
    db.update_recipe(conn, recipe_id, dict(sample, title="Novo"))
    assert db.get_html(conn, recipe_id) == PAGE
    assert db.get_recipe(conn, recipe_id)["data"]["title"] == "Novo"

    db.update_recipe(conn, recipe_id, sample, "<html>nova</html>")
    assert db.get_html(conn, recipe_id) == "<html>nova</html>"


@sqlite_only
def test_init_db_creates_missing_parent_directory(tmp_path, use_db):
    target = tmp_path / "nested" / "db" / "recipes.db"
    use_db(target)
    db.init_db()
    assert target.is_file()


@sqlite_only
def test_migrates_legacy_volume_database(tmp_path, monkeypatch, use_db, sample):
    """An existing ``/data/recipes.db`` (and sidecars) moves to ``/data/db/recipes.db``."""
    volume = tmp_path / "data"
    volume.mkdir()
    legacy = volume / "recipes.db"

    use_db(legacy)
    db.init_db()
    legacy_conn = db.connect()
    try:
        recipe_id = db.insert_recipe(legacy_conn, URL, sample, PAGE)
        db.save_to_library(legacy_conn, db.local_user(legacy_conn)["id"], recipe_id)
    finally:
        legacy_conn.close()
    (volume / "recipes.db-wal").write_bytes(b"")

    target = volume / "db" / "recipes.db"
    monkeypatch.setattr(db, "DOCKER_VOLUME_DIR", volume)
    use_db(target)

    with TestClient(app) as c:
        assert c.get("/api/recipes").json()["count"] == 1
    assert target.is_file()
    assert not legacy.exists()
    assert not (volume / "recipes.db-wal").exists()
    assert (volume / "db" / "recipes.db-wal").is_file()


@sqlite_only
def test_does_not_overwrite_existing_target_with_legacy_database(tmp_path, monkeypatch, use_db, sample):
    volume = tmp_path / "data"
    legacy = volume / "recipes.db"
    target = volume / "db" / "recipes.db"

    use_db(legacy)
    db.init_db()

    use_db(target)
    db.init_db()
    target_conn = db.connect()
    try:
        db.insert_recipe(target_conn, URL, sample, PAGE)
    finally:
        target_conn.close()

    monkeypatch.setattr(db, "DOCKER_VOLUME_DIR", volume)
    db.init_db()
    target_conn = db.connect()
    try:
        assert len(db.all_sources(target_conn)) == 1
    finally:
        target_conn.close()
    assert legacy.is_file()


@sqlite_only
def test_local_subdirectory_does_not_move_parent_database(tmp_path, monkeypatch, use_db):
    volume = tmp_path / "data"
    volume.mkdir()
    monkeypatch.setattr(db, "DOCKER_VOLUME_DIR", volume)

    local_dir = tmp_path / "local"
    parent_db = local_dir / "recipes.db"
    use_db(parent_db)
    db.init_db()

    nested_db = local_dir / "db" / "recipes.db"
    use_db(nested_db)
    db.init_db()

    assert parent_db.is_file()
    assert nested_db.is_file()


@sqlite_only
def test_init_db_handles_in_memory_target(tmp_path, monkeypatch, use_db):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RECIPES_DB", ":memory:")
    db.get_settings.cache_clear()
    db.init_db()
    assert not (tmp_path / ":memory:").exists()


def test_database_url_must_be_postgres(monkeypatch):
    monkeypatch.setenv("RECIPES_DATABASE_URL", "mysql://user:s3cret@host/recipes")
    with pytest.raises(ValidationError, match="must start with postgresql://") as error:
        Settings()
    assert "s3cret" not in str(error.value)


def test_blank_database_url_means_sqlite(monkeypatch):
    monkeypatch.setenv("RECIPES_DATABASE_URL", "")
    assert Settings().database_url is None
