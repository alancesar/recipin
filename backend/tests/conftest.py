"""Shared fixtures: an isolated database, the API client and scraper fakes."""

from __future__ import annotations

import gzip
import json
import os
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from recipes import scraper
from recipes.app import app
from recipes.config import get_settings

PAGES_DIR = Path(__file__).parent / "pages"
URL = "https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"
DERIVED_FIELDS = {"categories", "instruction_sections"}
"""Fields that ``scraper.parse`` adds to recipe-scrapers' JSON."""
PAGE = "<html><body>página de teste</body></html>"
"""HTML that the faked ``scraper.scrape`` returns."""

TEST_DATABASE_URL = os.environ.get("RECIPES_TEST_DATABASE_URL")
"""Runs the tests on this Postgres database instead of SQLite, **erasing** it before each one."""
sqlite_only = pytest.mark.skipif(bool(TEST_DATABASE_URL), reason="about the SQLite file")


def stored_page(name: str) -> str:
    """The HTML of a page stored in ``pages/<name>.html.gz``."""
    return gzip.decompress((PAGES_DIR / f"{name}.html.gz").read_bytes()).decode("utf-8")


def stored_json_ld(name: str) -> Any:
    """The first JSON-LD block of a stored page."""
    match = re.search(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", stored_page(name), re.S)
    assert match, f"{name} has no JSON-LD"
    return json.loads(match.group(1))


@pytest.fixture
def sample() -> dict[str, Any]:
    """recipe-scrapers' JSON for a stored TudoGostoso page (``pages/tudogostoso-bolo-de-cenoura.json``).

    Leaves out the fields the parser derives, so tests that change ``category``
    or ``instructions_list`` see them derived again.
    """
    recipe = json.loads((PAGES_DIR / "tudogostoso-bolo-de-cenoura.json").read_text())["recipe"]
    return {k: v for k, v in recipe.items() if k not in DERIVED_FIELDS}


@pytest.fixture
def use_db(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[Path], None]]:
    """Points the settings at a database file, or at an empty test database in Postgres."""

    def use(path: Path) -> None:
        monkeypatch.setenv("RECIPES_DB", str(path))
        if TEST_DATABASE_URL:
            with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as conn:
                conn.execute("DROP SCHEMA public CASCADE")
                conn.execute("CREATE SCHEMA public")
            monkeypatch.setenv("RECIPES_DATABASE_URL", TEST_DATABASE_URL)
        get_settings.cache_clear()

    yield use
    get_settings.cache_clear()


@pytest.fixture
def client(tmp_path: Path, use_db: Callable[[Path], None]) -> Iterator[TestClient]:
    use_db(tmp_path / "test.db")
    with TestClient(app) as c:
        yield c


@pytest.fixture
def scrape_returns(monkeypatch: pytest.MonkeyPatch) -> Callable[[dict[str, Any]], None]:
    """Makes ``scraper.scrape`` return the given data (``canonical_url`` defaults to the URL)."""

    def use(data: dict[str, Any]) -> None:
        monkeypatch.setattr(
            scraper,
            "scrape",
            lambda url, **_: scraper.Scraped(dict(data, canonical_url=data.get("canonical_url", url)), PAGE),
        )

    return use


@pytest.fixture
def fetch_returns(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Makes ``scraper.fetch_html`` return the given HTML, so the real parsing runs."""

    def use(html: str) -> None:
        monkeypatch.setattr(scraper, "fetch_html", lambda url, timeout: html)

    return use


@pytest.fixture
def add(
    client: TestClient, sample: dict[str, Any], scrape_returns: Callable[[dict[str, Any]], None]
) -> Callable[..., int]:
    """Saves the sample recipe at ``https://x.com/{n}`` with the given fields and returns its id."""

    def add(n: int, **fields: Any) -> int:
        scrape_returns(dict(sample, canonical_url=f"https://x.com/{n}", **fields))
        recipe_id: int = client.post("/api/recipes", json={"url": f"https://x.com/{n}"}).json()["id"]
        return recipe_id

    return add
