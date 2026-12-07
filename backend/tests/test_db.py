"""SQLite layer: migrations and connection handling."""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from recipes import db
from recipes.app import app

from conftest import PAGE, URL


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
    conn = db.connect()
    try:
        # saved before pages were stored: no page until recipes-refresh --missing-html
        assert db.all_sources(conn) == [db.Source(1, URL, has_html=False)]
        assert db.get_html(conn, 1) is None
    finally:
        conn.close()


def test_init_db_closes_its_connection(tmp_path, monkeypatch, use_db):
    use_db(tmp_path / "test.db")
    opened: list[sqlite3.Connection] = []
    real_connect = db.connect

    def tracking_connect():
        conn = real_connect()
        opened.append(conn)
        return conn

    monkeypatch.setattr(db, "connect", tracking_connect)
    db.init_db()
    assert opened
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError):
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
            db.list_facet(conn, "data; DROP TABLE recipes")  # type: ignore[arg-type]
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
    blob = conn.execute("SELECT html FROM recipes WHERE id = ?", (recipe_id,)).fetchone()[0]
    assert len(blob) < len(html) / 10
    assert db.all_sources(conn) == [db.Source(recipe_id, URL, has_html=True)]


def test_update_keeps_the_page_unless_given(conn, sample):
    recipe_id = db.insert_recipe(conn, URL, sample, PAGE)
    db.update_recipe(conn, recipe_id, dict(sample, title="Novo"))
    assert db.get_html(conn, recipe_id) == PAGE
    assert db.get_recipe(conn, recipe_id)["data"]["title"] == "Novo"

    db.update_recipe(conn, recipe_id, sample, "<html>nova</html>")
    assert db.get_html(conn, recipe_id) == "<html>nova</html>"
