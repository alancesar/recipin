"""REST service for the recipe library."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Annotated
from urllib.parse import urlsplit

import uvicorn
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware

from . import db, presenters, scraper
from .config import get_settings
from .normalize import slugify
from .schemas import (
    ErrorResponse,
    NamedCount,
    Recipe,
    RecipeCreate,
    RecipeList,
    RecipeSummary,
)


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

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/recipes", response_model=RecipeList)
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


@router.get("/categories", response_model=list[NamedCount])
def list_categories(conn: Conn) -> list[NamedCount]:
    """Categories in use in the library, most frequent first."""
    return [NamedCount(**c) for c in db.list_categories(conn)]


@router.get("/authors", response_model=list[NamedCount])
def list_authors(conn: Conn) -> list[NamedCount]:
    """Authors with recipes in the library."""
    return [NamedCount(**a) for a in db.list_facet(conn, "author")]


@router.get("/sites", response_model=list[NamedCount])
def list_sites(conn: Conn) -> list[NamedCount]:
    """Sites the recipes come from."""
    return [NamedCount(**s) for s in db.list_facet(conn, "site")]


@router.get(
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
    return presenters.to_recipe(row)


@router.post(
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
        return presenters.to_recipe(existing)

    try:
        data, html = scraper.scrape(url)
    except scraper.FetchError as exc:
        logger.warning("Could not fetch %s: %s", url, exc)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            {"code": "fetch_failed", "message": "Não foi possível abrir o link."},
        ) from exc
    except scraper.NotARecipeError as exc:
        logger.info("No recipe found at %s: %s", url, exc)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {
                "code": "recipe_not_found",
                "message": "Não encontramos uma receita nessa página.",
            },
        ) from exc

    source_url = _source_url(url, data.get("canonical_url"))
    existing = db.get_by_url(conn, source_url)
    if existing:
        response.status_code = status.HTTP_200_OK
        return presenters.to_recipe(existing)

    recipe_id = db.insert_recipe(conn, source_url, data, html)
    if recipe_id is None:
        # Another request saved the same URL between the lookup and the insert.
        response.status_code = status.HTTP_200_OK
        row = db.get_by_url(conn, source_url)
    else:
        logger.info("Saved recipe #%d from %s", recipe_id, source_url)
        row = db.get_recipe(conn, recipe_id)
    if row is None:
        raise RuntimeError(f"recipe for {source_url} vanished right after being saved")
    return presenters.to_recipe(row)


app.include_router(router)


def _site_host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def _source_url(url: str, canonical: str | None) -> str:
    """The URL to save the recipe under: the page's canonical URL when it is on the
    same site as ``url``, so tracking parameters and alternate paths collapse into one
    recipe. A canonical on another site (Epicurious copies point at Bon Appétit) is
    ignored, so the recipe stays with the site the user saved it from."""
    if canonical and _site_host(canonical) == _site_host(url):
        return canonical
    return url


def run() -> None:
    """Entry point of ``uv run recipes``."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
    settings = get_settings()
    uvicorn.run("recipes.app:app", host=settings.host, port=settings.port)
