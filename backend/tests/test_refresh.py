"""``recipes-refresh``: downloads the saved recipes again."""

import pytest

from recipes import db, refresh, scraper


@pytest.fixture
def saved(tmp_path, use_db, sample):
    """Two saved recipes; returns their ids."""
    use_db(tmp_path / "test.db")
    db.init_db()
    conn = db.connect()
    try:
        return [
            db.insert_recipe(conn, f"https://x.com/{n}", dict(sample, title=f"Antiga {n}")) for n in (1, 2)
        ]
    finally:
        conn.close()


def titles() -> list[str]:
    conn = db.connect()
    try:
        return [db.get_recipe(conn, recipe_id)["data"]["title"] for recipe_id, _ in db.all_sources(conn)]
    finally:
        conn.close()


def test_refresh_updates_every_recipe(saved, monkeypatch, sample, capsys):
    monkeypatch.setattr(scraper, "scrape", lambda url, **_: dict(sample, title=f"Nova {url[-1]}"))
    assert refresh.main([]) == 0
    assert titles() == ["Nova 1", "Nova 2"]
    assert "updated: Nova 1" in capsys.readouterr().out


def test_refresh_only_given_ids(saved, monkeypatch, sample):
    monkeypatch.setattr(scraper, "scrape", lambda url, **_: dict(sample, title="Nova"))
    assert refresh.main([str(saved[1])]) == 0
    assert titles() == ["Antiga 1", "Nova"]


def test_refresh_reports_failures(saved, monkeypatch, capsys):
    def fail(url, **_):
        raise scraper.FetchError("offline")

    monkeypatch.setattr(scraper, "scrape", fail)
    assert refresh.main([]) == 1
    assert titles() == ["Antiga 1", "Antiga 2"]
    assert f"#{saved[0]} failed: offline" in capsys.readouterr().err
