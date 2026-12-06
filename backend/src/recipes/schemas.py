"""API request and response models."""

from __future__ import annotations

from pydantic import BaseModel, HttpUrl


class RecipeCreate(BaseModel):
    url: HttpUrl


class Category(BaseModel):
    name: str
    slug: str


class CategoryCount(Category):
    count: int


class Named(BaseModel):
    """Author or site: a display name and a slug for filtering."""

    name: str
    slug: str


class NamedCount(Named):
    count: int


class RecipeSummary(BaseModel):
    id: int
    title: str
    categories: list[Category] = []
    author: Named | None = None
    site: Named | None = None
    image: str | None = None
    site_name: str | None = None
    host: str | None = None
    total_time: int | None = None
    yields: str | None = None
    rating: float | None = None
    ratings_count: int | None = None
    created_at: str


class RecipeList(BaseModel):
    count: int
    items: list[RecipeSummary]


class IngredientGroup(BaseModel):
    name: str | None = None
    ingredients: list[str]


class InstructionGroup(BaseModel):
    name: str | None = None
    steps: list[str]


class Recipe(RecipeSummary):
    description: str | None = None
    prep_time: int | None = None
    cook_time: int | None = None
    canonical_url: str | None = None
    ingredients_count: int
    ingredient_groups: list[IngredientGroup]
    instruction_groups: list[InstructionGroup]


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    detail: ErrorDetail
