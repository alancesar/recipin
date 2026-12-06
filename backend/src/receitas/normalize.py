"""Normalização de campos vindos dos sites: categorias, autor, slugs e busca."""

from __future__ import annotations

import re
import unicodedata


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def categories_of(data: dict) -> list[str]:
    """Categorias da receita, sem repetição e na ordem original.

    Fontes, da mais confiável para a menos:
    - ``categories``: lista do ``recipeCategory`` do schema.org, salva pelo scraper;
    - ``category``: string do recipe-scrapers, que junta listas com vírgula
      ("Bebidas,Drinques" ou até "Carnes,Carnes").
    """
    raw = [c for c in _as_list(data.get("categories")) if isinstance(c, str)]
    if not raw and isinstance(data.get("category"), str):
        raw = data["category"].split(",")

    seen: set[str] = set()
    result: list[str] = []
    for name in raw:
        name = re.sub(r"\s+", " ", name).strip()
        key = name.casefold()
        if name and key not in seen:
            seen.add(key)
            result.append(name)
    return result


def fold(text: str) -> str:
    """Minúsculas, sem acentos e com espaços simples: base para slugs e buscas."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", plain).strip().casefold()


def slugify(text: str) -> str:
    """"Bebidas para brindar" → "bebidas-para-brindar"; "Pães & Salgados" → "paes-salgados"."""
    return re.sub(r"[^a-z0-9]+", "-", fold(text)).strip("-")


def category_items(data: dict) -> list[dict]:
    """Categorias com slug, como ficam na coluna ``categories`` e na API."""
    items: list[dict] = []
    seen: set[str] = set()
    for name in categories_of(data):
        slug = slugify(name)
        if slug and slug not in seen:
            seen.add(slug)
            items.append({"name": name, "slug": slug})
    return items
