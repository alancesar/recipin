"""Shared fixtures: an isolated database, the API client and scraper fakes."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from recipes import scraper
from recipes.app import app
from recipes.config import get_settings

SAMPLES_DIR = Path(__file__).parent.parent
URL = "https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"
PAGE = "<html><body>página de teste</body></html>"
"""HTML that the faked ``scraper.scrape`` returns."""


def load_sample(name: str) -> Any:
    return json.loads((SAMPLES_DIR / name).read_text())


@pytest.fixture
def sample() -> dict[str, Any]:
    """recipe-scrapers' JSON for a TudoGostoso recipe (``sample.json``)."""
    data: dict[str, Any] = load_sample("sample.json")
    return data


@pytest.fixture
def use_db(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[Path], None]]:
    """Points the settings at a database file."""

    def use(path: Path) -> None:
        monkeypatch.setenv("RECIPES_DB", str(path))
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
        recipe_id: int = client.post("/recipes", json={"url": f"https://x.com/{n}"}).json()["id"]
        return recipe_id

    return add
