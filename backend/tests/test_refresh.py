"""``recipes-refresh``: downloads the saved recipes again."""

import pytest

from recipes import db, refresh, scraper

from conftest import PAGE


@pytest.fixture
def saved(tmp_path, use_db, sample):
    """Two saved recipes; returns their ids."""
    use_db(tmp_path / "test.db")
    db.init_db()
    conn = db.connect()
    try:
        return [
            db.insert_recipe(conn, f"https://x.com/{n}", dict(sample, title=f"Antiga {n}"), PAGE)
            for n in (1, 2)
        ]
    finally:
        conn.close()


def titles() -> list[str]:
    conn = db.connect()
    try:
        return [db.get_recipe(conn, s.id)["data"]["title"] for s in db.all_sources(conn)]
    finally:
        conn.close()


def pages() -> list[str | None]:
    conn = db.connect()
    try:
        return [db.get_html(conn, s.id) for s in db.all_sources(conn)]
    finally:
        conn.close()


def new_version(sample):
    """Fakes ``scraper.scrape``: title and page say "Nova <last char of the URL>"."""
    return lambda url, **_: scraper.Scraped(
        dict(sample, title=f"Nova {url[-1]}"), f"<html>Nova {url[-1]}</html>"
    )


def test_refresh_updates_every_recipe(saved, monkeypatch, sample, capsys):
    monkeypatch.setattr(scraper, "scrape", new_version(sample))
    assert refresh.main([]) == 0
    assert titles() == ["Nova 1", "Nova 2"]
    assert pages() == ["<html>Nova 1</html>", "<html>Nova 2</html>"]
    assert "updated: Nova 1" in capsys.readouterr().out


def test_refresh_only_given_ids(saved, monkeypatch, sample):
    monkeypatch.setattr(scraper, "scrape", new_version(sample))
    assert refresh.main([str(saved[1])]) == 0
    assert titles() == ["Antiga 1", "Nova 2"]


def test_refresh_only_recipes_without_page(saved, monkeypatch, sample):
    conn = db.connect()
    with conn.transaction():
        conn.execute("UPDATE recipes SET html = NULL WHERE id = :id", {"id": saved[1]})
    conn.close()
    monkeypatch.setattr(scraper, "scrape", new_version(sample))
    assert refresh.main(["--missing-html"]) == 0
    assert titles() == ["Antiga 1", "Nova 2"]
    assert pages() == [PAGE, "<html>Nova 2</html>"]


def test_refresh_reports_failures(saved, monkeypatch, capsys):
    def fail(url, **_):
        raise scraper.FetchError("offline")

    monkeypatch.setattr(scraper, "scrape", fail)
    assert refresh.main([]) == 1
    assert titles() == ["Antiga 1", "Antiga 2"]
    assert pages() == [PAGE, PAGE]
    assert f"#{saved[0]} failed: offline" in capsys.readouterr().err
