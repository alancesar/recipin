"""The parser against real pages stored by the app (``tests/pages``).

Each ``<name>.html.gz`` is a page as kept in the ``html`` column, and
``<name>.json`` holds its URL and the recipe it should parse into. After an
intended parser change, rewrite the expected JSON with::

    RECIPES_UPDATE_PAGES=1 uv run pytest tests/test_pages.py
"""

import gzip
import json
import os
from pathlib import Path

import pytest

from recipes import scraper

PAGES_DIR = Path(__file__).parent / "pages"
PAGES = sorted(p.name.removesuffix(".html.gz") for p in PAGES_DIR.glob("*.html.gz"))


def test_there_are_pages():
    assert PAGES


@pytest.mark.parametrize("name", PAGES)
def test_page_parses_into_expected_recipe(name):
    html = gzip.decompress((PAGES_DIR / f"{name}.html.gz").read_bytes()).decode("utf-8")
    expected_path = PAGES_DIR / f"{name}.json"
    expected = json.loads(expected_path.read_text())

    # Same JSON round trip as the database, so types compare the way they are stored.
    recipe = json.loads(json.dumps(scraper.parse(html, expected["url"]), ensure_ascii=False, default=str))

    if os.environ.get("RECIPES_UPDATE_PAGES"):
        expected_path.write_text(
            json.dumps({"url": expected["url"], "recipe": recipe}, ensure_ascii=False, indent=2) + "\n"
        )
    assert recipe == expected["recipe"]


def test_panelinha_groups_ingredients_by_section():
    """Panelinha's groups come from the HTML, not the JSON-LD."""
    recipe = json.loads((PAGES_DIR / "panelinha-drinque-de-sidra.json").read_text())["recipe"]
    assert [g["purpose"] for g in recipe["ingredient_groups"]] == ["PARA O GELO DE LARANJA", "PARA O DRINQUE"]
