"""Builds the API responses from the stored recipe JSON."""

from __future__ import annotations

from .normalize import author_item, category_items, site_item
from .schemas import IngredientGroup, InstructionGroup, Recipe
from .types import RecipeData, StoredRecipe


def _ingredient_groups(data: RecipeData) -> list[IngredientGroup]:
    groups = [
        IngredientGroup(name=g.get("purpose"), ingredients=g.get("ingredients") or [])
        for g in data.get("ingredient_groups") or []
        if g.get("ingredients")
    ]
    if not groups and data.get("ingredients"):
        groups = [IngredientGroup(name=None, ingredients=data["ingredients"])]
    return groups


def _instruction_groups(data: RecipeData, headings: set[str]) -> list[InstructionGroup]:
    """Instruction sections.

    Uses the schema.org sections when the scraper found them; otherwise splits
    ``instructions_list`` using the ingredient group names as headings.
    """
    if data.get("instruction_sections"):
        return [
            InstructionGroup(name=s.get("name"), steps=s["steps"])
            for s in data["instruction_sections"]
            if s.get("steps")
        ]
    groups: list[InstructionGroup] = []
    current: InstructionGroup | None = None
    for item in data.get("instructions_list") or []:
        text = item.strip()
        if not text:
            continue
        if text in headings:
            current = InstructionGroup(name=text, steps=[])
            groups.append(current)
            continue
        if current is None:
            current = InstructionGroup(name=None, steps=[])
            groups.append(current)
        current.steps.append(text)
    return [g for g in groups if g.steps]


def to_recipe(row: StoredRecipe) -> Recipe:
    data = row["data"]
    ingredient_groups = _ingredient_groups(data)
    headings = {g.name for g in ingredient_groups if g.name}
    return Recipe(
        id=row["id"],
        created_at=row["created_at"],
        title=data["title"],
        categories=category_items(data),
        image=data.get("image"),
        site_name=data.get("site_name"),
        host=data.get("host"),
        total_time=data.get("total_time"),
        yields=data.get("yields"),
        rating=data.get("ratings"),
        ratings_count=data.get("ratings_count"),
        description=data.get("description"),
        author=author_item(data),
        site=site_item(data),
        prep_time=data.get("prep_time"),
        cook_time=data.get("cook_time"),
        canonical_url=data.get("canonical_url"),
        ingredients_count=sum(len(g.ingredients) for g in ingredient_groups),
        ingredient_groups=ingredient_groups,
        instruction_groups=_instruction_groups(data, headings),
    )
