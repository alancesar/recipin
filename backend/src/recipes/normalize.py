"""Normalization of fields coming from the sites: categories, author, slugs and search."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from .types import NamedItem, RecipeData

_SPACES = re.compile(r"\s+")


def as_list(value: Any) -> list[Any]:
    """``None`` → ``[]``, a list as is, anything else wrapped in a list."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def collapse_spaces(text: str) -> str:
    """Single spaces, trimmed."""
    return _SPACES.sub(" ", text).strip()


def categories_of(data: RecipeData) -> list[str]:
    """The recipe's categories, without duplicates, in their original order.

    Sources, from most to least reliable:
    - ``categories``: the schema.org ``recipeCategory`` list, saved by the scraper;
    - ``category``: recipe-scrapers' string, which joins lists with commas
      ("Bebidas,Drinques" or even "Carnes,Carnes").
    """
    raw = [c for c in as_list(data.get("categories")) if isinstance(c, str)]
    if not raw and isinstance(data.get("category"), str):
        raw = data["category"].split(",")

    seen: set[str] = set()
    result: list[str] = []
    for item in raw:
        name = collapse_spaces(item)
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            result.append(name)
    return result


def fold(text: str) -> str:
    """Lowercase, no accents, single spaces: the basis for slugs and search."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return collapse_spaces(plain).casefold()


def slugify(text: str) -> str:
    """URL-safe slug: "Bebidas para brindar" → "bebidas-para-brindar"; "Pães & Salgados" → "paes-salgados"."""
    return re.sub(r"[^a-z0-9]+", "-", fold(text)).strip("-")


def category_items(data: RecipeData) -> list[NamedItem]:
    """Categories with slugs, as stored in the ``categories`` column and returned by the API."""
    items: list[NamedItem] = []
    seen: set[str] = set()
    for name in categories_of(data):
        slug = slugify(name)
        if slug and slug not in seen:
            seen.add(slug)
            items.append({"name": name, "slug": slug})
    return items


def _clean_name(name: str) -> str:
    """Collapses spaces and undoes ALL CAPS ("CLAUDIA KARAM" → "Claudia Karam")."""
    name = collapse_spaces(name)
    letters = re.sub(r"[^\w]", "", name)
    if letters and letters.isupper() and len(letters) > 3:
        name = " ".join(w.capitalize() if w.isupper() else w for w in name.split(" "))
    return name


def author_item(data: RecipeData) -> NamedItem | None:
    """The recipe author with a slug. It may be a person or the site's own brand."""
    author = data.get("author")
    if isinstance(author, list):
        author = next((a for a in author if isinstance(a, str) and a.strip()), None)
    if not isinstance(author, str) or not author.strip():
        return None
    name = _clean_name(author)
    slug = slugify(name)
    return {"name": name, "slug": slug} if slug else None


def site_item(data: RecipeData) -> NamedItem | None:
    """The source site. The name is ``site_name`` without its tagline ("Panelinha -
    Receitas que funcionam" → "Panelinha"); the slug comes from the domain, which is stable."""
    host = str(data.get("host") or "").strip().lower().removeprefix("www.")
    site_name = data.get("site_name")
    raw = site_name.strip() if isinstance(site_name, str) else ""
    name = re.split(r"\s+[-|\u2013\u2014:]\s+", raw)[0].strip() if raw else ""
    name = _clean_name(name) or host
    slug = slugify(host or name)
    return {"name": name, "slug": slug} if slug else None
