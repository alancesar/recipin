"""REST service for the recipe library."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware

from . import db, scraper
from .config import get_settings
from .normalize import author_item, category_items, site_item, slugify
from .schemas import (
    ErrorResponse,
    IngredientGroup,
    InstructionGroup,
    NamedCount,
    Recipe,
    RecipeCreate,
    RecipeList,
    RecipeSummary,
)
from .types import RecipeData, StoredRecipe


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.init_db()
    yield


app = FastAPI(title="ReciPin", version=version("recipes"), lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

logger = logging.getLogger(__name__)

Conn = Annotated[sqlite3.Connection, Depends(db.get_connection)]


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


def _to_recipe(row: StoredRecipe) -> Recipe:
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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/recipes", response_model=RecipeList)
def list_recipes(
    conn: Conn,
    category: Annotated[str | None, Query(description="Category slug, e.g. `bolos-e-tortas-doces`")] = None,
    q: Annotated[str | None, Query(description="Part of the title; ignores accents and case")] = None,
    author: Annotated[str | None, Query(description="Author slug, e.g. `panelinha`")] = None,
    site: Annotated[
        str | None, Query(description="Site slug (from the domain), e.g. `tudogostoso-com-br`")
    ] = None,
    limit: Annotated[
        int | None, Query(ge=1, le=500, description="Maximum number of items; `count` still has the total")
    ] = None,
) -> RecipeList:
    count, rows = db.list_recipes(
        conn,
        category=slugify(category) if category else None,
        q=q,
        author=slugify(author) if author else None,
        site=slugify(site) if site else None,
        limit=limit,
    )
    return RecipeList(count=count, items=[RecipeSummary(**row) for row in rows])


@app.get("/categories", response_model=list[NamedCount])
def list_categories(conn: Conn) -> list[NamedCount]:
    """Categories in use in the library, most frequent first."""
    return [NamedCount(**c) for c in db.list_categories(conn)]


@app.get("/authors", response_model=list[NamedCount])
def list_authors(conn: Conn) -> list[NamedCount]:
    """Authors with recipes in the library."""
    return [NamedCount(**a) for a in db.list_facet(conn, "author")]


@app.get("/sites", response_model=list[NamedCount])
def list_sites(conn: Conn) -> list[NamedCount]:
    """Sites the recipes come from."""
    return [NamedCount(**s) for s in db.list_facet(conn, "site")]


@app.get(
    "/recipes/{recipe_id}",
    response_model=Recipe,
    responses={404: {"model": ErrorResponse}},
)
def get_recipe(recipe_id: int, conn: Conn) -> Recipe:
    row = db.get_recipe(conn, recipe_id)
    if row is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            {"code": "not_found", "message": "Receita não encontrada."},
        )
    return _to_recipe(row)


@app.post(
    "/recipes",
    response_model=Recipe,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": Recipe, "description": "The recipe was already in the library"},
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
)
def create_recipe(payload: RecipeCreate, conn: Conn, response: Response) -> Recipe:
    url = str(payload.url)

    existing = db.get_by_url(conn, url)
    if existing:
        response.status_code = status.HTTP_200_OK
        return _to_recipe(existing)

    try:
        data = scraper.scrape(url)
    except scraper.FetchError as exc:
        logger.warning("Could not fetch %s: %s", url, exc)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            {"code": "fetch_failed", "message": "Não foi possível abrir o link."},
        ) from exc
    except scraper.NotARecipeError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {
                "code": "recipe_not_found",
                "message": "Não encontramos uma receita nessa página.",
            },
        ) from exc

    source_url = data.get("canonical_url") or url
    existing = db.get_by_url(conn, source_url)
    if existing:
        response.status_code = status.HTTP_200_OK
        return _to_recipe(existing)

    recipe_id = db.insert_recipe(conn, source_url, data)
    if recipe_id is None:
        # Another request saved the same URL between the lookup and the insert.
        response.status_code = status.HTTP_200_OK
        row = db.get_by_url(conn, source_url)
    else:
        row = db.get_recipe(conn, recipe_id)
    if row is None:
        raise RuntimeError(f"recipe for {source_url} vanished right after being saved")
    return _to_recipe(row)


def run() -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run("recipes.app:app", host=settings.host, port=settings.port)
