"""``recipes-reparse``: parses the stored pages again, without network access."""

import json

import pytest

from recipes import db, reparse, scraper


def page(title: str) -> str:
    ld = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": title,
        "recipeIngredient": ["3 cenouras"],
        "recipeInstructions": "Bata tudo e asse.",
    }
    return f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head></html>'


@pytest.fixture
def saved(tmp_path, use_db, sample, monkeypatch):
    """Two recipes whose stored pages have newer titles than their JSON; returns their ids."""
    use_db(tmp_path / "test.db")
    db.init_db()
    conn = db.connect()
    try:
        ids = [
            db.insert_recipe(conn, f"https://x.com/{n}", dict(sample, title=f"Antiga {n}"), page(f"Nova {n}"))
            for n in (1, 2)
        ]
        for recipe_id in ids:
            db.save_to_library(conn, db.local_user(conn)["id"], recipe_id)
    finally:
        conn.close()

    def offline(url, timeout):
        raise AssertionError("reparse must not download pages")

    monkeypatch.setattr(scraper, "fetch_html", offline)
    return ids


def titles() -> list[str]:
    conn = db.connect()
    try:
        return [db.get_recipe(conn, s.id)["data"]["title"] for s in db.all_sources(conn)]
    finally:
        conn.close()


def test_reparse_every_recipe(saved, capsys):
    assert reparse.main([]) == 0
    assert titles() == ["Nova 1", "Nova 2"]
    assert f"#{saved[0]} updated: Nova 1" in capsys.readouterr().out


def test_reparse_only_given_ids(saved):
    assert reparse.main([str(saved[1])]) == 0
    assert titles() == ["Antiga 1", "Nova 2"]


def test_reparse_updates_derived_columns(saved):
    reparse.main([])
    conn = db.connect()
    try:
        _, items = db.list_recipes(conn, db.local_user(conn)["id"], q="nova")
    finally:
        conn.close()
    assert [i["title"] for i in items] == ["Nova 2", "Nova 1"]


def test_reparse_skips_recipes_without_page(saved, capsys):
    conn = db.connect()
    with conn.transaction():
        conn.execute("UPDATE recipes SET html = NULL WHERE id = :id", {"id": saved[0]})
    conn.close()
    assert reparse.main([]) == 0
    assert titles() == ["Antiga 1", "Nova 2"]
    assert f"#{saved[0]} skipped: no stored page" in capsys.readouterr().err


def test_reparse_keeps_recipe_when_page_no_longer_parses(saved, capsys):
    conn = db.connect()
    db.update_recipe(conn, saved[0], db.get_recipe(conn, saved[0])["data"], "<html>sem receita</html>")
    conn.close()
    assert reparse.main([]) == 1
    assert titles() == ["Antiga 1", "Nova 2"]
    assert f"#{saved[0]} failed:" in capsys.readouterr().err
