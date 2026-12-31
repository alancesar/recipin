"""REST service for the recipe library."""

from __future__ import annotations

import logging
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Annotated
from urllib.parse import urlsplit

import uvicorn
from fastapi import APIRouter, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.metrics import MeterProvider
from opentelemetry.trace import TracerProvider
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import auth, db, presenters, scraper, telemetry
from .config import get_settings
from .deps import Conn, CurrentUser
from .engine import Connection
from .normalize import slugify
from .schemas import (
    ErrorResponse,
    NamedCount,
    Recipe,
    RecipeCreate,
    RecipeList,
    RecipeSummary,
)

HEALTH_PATH = "/api/health"

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


class _RequestLoggingMiddleware:
    """Logs one structured record per HTTP request inside the active OTel span."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        method: str = scope["method"]
        path: str = scope["path"]
        request_id = _header_value(scope, b"x-request-id") or secrets.token_hex(8)
        status_code = 500
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self._app(scope, receive, send_wrapper)
        except Exception:
            elapsed = time.perf_counter() - start
            route = _route_path(scope)
            telemetry.record_http_request(
                elapsed,
                method=method,
                route=route or "unmatched",
                status_code=500,
            )
            logger.exception(
                "request",
                extra={
                    "method": method,
                    "path": path,
                    "route": route,
                    "status": 500,
                    "duration_ms": round(elapsed * 1000, 2),
                    "request_id": request_id,
                },
            )
            raise

        if path == HEALTH_PATH and status_code == status.HTTP_200_OK:
            return

        elapsed = time.perf_counter() - start
        route = _route_path(scope)
        telemetry.record_http_request(
            elapsed,
            method=method,
            route=route or "unmatched",
            status_code=status_code,
        )
        level = (
            logging.ERROR if status_code >= 500 else logging.WARNING if status_code >= 400 else logging.INFO
        )
        logger.log(
            level,
            "request",
            extra={
                "method": method,
                "path": path,
                "route": route,
                "status": status_code,
                "duration_ms": round(elapsed * 1000, 2),
                "request_id": request_id,
            },
        )


def _header_value(scope: Scope, name: bytes) -> str | None:
    for header_name, value in scope.get("headers") or ():
        if header_name.lower() == name:
            decoded: str = value.decode("latin-1").strip()
            if decoded:
                return decoded
    return None


def _route_path(scope: Scope) -> str | None:
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else None


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/recipes", response_model=RecipeList)
def list_recipes(
    conn: Conn,
    user: CurrentUser,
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
        user["id"],
        category=slugify(category) if category else None,
        q=q,
        author=slugify(author) if author else None,
        site=slugify(site) if site else None,
        limit=limit,
    )
    return RecipeList(count=count, items=[RecipeSummary(**row) for row in rows])


@router.get("/categories", response_model=list[NamedCount])
def list_categories(conn: Conn, user: CurrentUser) -> list[NamedCount]:
    """Categories in use in the library, most frequent first."""
    return [NamedCount(**c) for c in db.list_categories(conn, user["id"])]


@router.get("/authors", response_model=list[NamedCount])
def list_authors(conn: Conn, user: CurrentUser) -> list[NamedCount]:
    """Authors with recipes in the library."""
    return [NamedCount(**a) for a in db.list_facet(conn, user["id"], "author")]


@router.get("/sites", response_model=list[NamedCount])
def list_sites(conn: Conn, user: CurrentUser) -> list[NamedCount]:
    """Sites the recipes come from."""
    return [NamedCount(**s) for s in db.list_facet(conn, user["id"], "site")]


@router.get(
    "/recipes/{recipe_id}",
    response_model=Recipe,
    responses={404: {"model": ErrorResponse}},
)
def get_recipe(recipe_id: int, conn: Conn, user: CurrentUser) -> Recipe:
    row = db.get_library_recipe(conn, user["id"], recipe_id)
    if row is None:
        raise _not_found()
    return presenters.to_recipe(row)


@router.delete(
    "/recipes/{recipe_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"model": ErrorResponse}},
)
def remove_recipe(recipe_id: int, conn: Conn, user: CurrentUser) -> None:
    """Takes the recipe out of the user's library; other people keep it in theirs."""
    if not db.remove_from_library(conn, user["id"], recipe_id):
        raise _not_found()
    logger.info(
        "Removed recipe #%d from library",
        recipe_id,
        extra={"recipe_id": recipe_id, "user_id": user["id"]},
    )


def _not_found() -> HTTPException:
    return HTTPException(
        status.HTTP_404_NOT_FOUND,
        {"code": "not_found", "message": "Receita não encontrada."},
    )


@router.post(
    "/recipes",
    response_model=Recipe,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": Recipe, "description": "The recipe was already in the user's library"},
        422: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
)
def create_recipe(payload: RecipeCreate, conn: Conn, user: CurrentUser, response: Response) -> Recipe:
    recipe_id = _import(conn, str(payload.url))
    if not db.save_to_library(conn, user["id"], recipe_id):
        response.status_code = status.HTTP_200_OK
    row = db.get_library_recipe(conn, user["id"], recipe_id)
    if row is None:
        raise RuntimeError(f"recipe #{recipe_id} vanished right after being saved")
    return presenters.to_recipe(row)


def _import(conn: Connection, url: str) -> int:
    """Id of the recipe at ``url``, downloading it only if nobody has imported it yet."""
    site = _site_host(url)
    recipe_id = db.find_recipe(conn, url)
    if recipe_id is not None:
        telemetry.record_recipe_import(result="cached", site=site)
        return recipe_id

    scrape_start = time.perf_counter()
    try:
        data, html = scraper.scrape(url)
    except scraper.FetchError as exc:
        telemetry.record_scraper_duration(
            time.perf_counter() - scrape_start, site=site, outcome="fetch_failed"
        )
        telemetry.record_recipe_import(result="fetch_failed", site=site)
        logger.warning("Could not fetch %s: %s", url, exc, extra={"url": url, "site": site})
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            {"code": "fetch_failed", "message": "Não foi possível abrir o link."},
        ) from exc
    except scraper.NotARecipeError as exc:
        telemetry.record_scraper_duration(
            time.perf_counter() - scrape_start, site=site, outcome="not_a_recipe"
        )
        telemetry.record_recipe_import(result="not_a_recipe", site=site)
        logger.info("No recipe found at %s: %s", url, exc, extra={"url": url, "site": site})
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {
                "code": "recipe_not_found",
                "message": "Não encontramos uma receita nessa página.",
            },
        ) from exc

    telemetry.record_scraper_duration(time.perf_counter() - scrape_start, site=site, outcome="ok")

    source_url = _source_url(url, data.get("canonical_url"))
    source_site = _site_host(source_url)
    recipe_id = db.find_recipe(conn, source_url)
    if recipe_id is not None:
        telemetry.record_recipe_import(result="cached", site=source_site)
        return recipe_id
    recipe_id = db.insert_recipe(conn, source_url, data, html)
    if recipe_id is None:
        # Another request saved the same URL between the lookup and the insert.
        recipe_id = db.find_recipe(conn, source_url)
        telemetry.record_recipe_import(result="cached", site=source_site)
    else:
        telemetry.record_recipe_import(result="created", site=source_site)
        logger.info(
            "Saved recipe #%d from %s",
            recipe_id,
            source_url,
            extra={"recipe_id": recipe_id, "source_url": source_url, "site": source_site},
        )
    if recipe_id is None:
        raise RuntimeError(f"recipe for {source_url} vanished right after being saved")
    return recipe_id


def create_app(
    *,
    tracer_provider: TracerProvider | None = None,
    meter_provider: MeterProvider | None = None,
    manage_telemetry: bool = True,
) -> FastAPI:
    """Builds the FastAPI application with middleware and OpenTelemetry instrumentation."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        telem = telemetry.setup() if manage_telemetry else telemetry.Telemetry()
        if manage_telemetry:
            telemetry.configure_logging(telem.log_handler)
            if telem.enabled:
                logger.info("Telemetry enabled", extra={"service": telemetry.service_name()})
        try:
            db.init_db()
            yield
        finally:
            telem.shutdown()

    application = FastAPI(title="ReciPin", version=version("recipes"), lifespan=lifespan)
    if get_settings().cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=get_settings().cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    application.add_middleware(_RequestLoggingMiddleware)
    application.include_router(router)
    application.include_router(auth.router)
    # Added last so OpenTelemetryMiddleware is outermost and spans wrap request logging.
    FastAPIInstrumentor.instrument_app(
        application,
        excluded_urls=HEALTH_PATH,
        exclude_spans=["receive", "send"],
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
    )
    return application


app = create_app()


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
    telemetry.configure_logging()
    settings = get_settings()
    uvicorn.run("recipes.app:app", host=settings.host, port=settings.port, access_log=False)
