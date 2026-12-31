"""Types shared by the scraper, the database layer and the API."""

from __future__ import annotations

from typing import Any, TypedDict

RecipeData = dict[str, Any]
"""The recipe JSON: recipe-scrapers' ``to_json()`` plus the keys the scraper adds
(``categories``, ``instruction_sections``, ``ingredient_groups``)."""


class NamedItem(TypedDict):
    """A category, author or site: a display name and a slug for filtering."""

    name: str
    slug: str


class NamedCountItem(NamedItem):
    count: int


class User(TypedDict):
    id: int
    name: str | None
    email: str | None
    picture: str | None


class StoredRecipe(TypedDict):
    id: int
    created_at: str
    """When it was imported or, read from someone's library, when they saved it."""
    data: RecipeData
