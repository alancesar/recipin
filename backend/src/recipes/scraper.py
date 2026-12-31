"""Page download and recipe extraction with recipe-scrapers."""

from __future__ import annotations

import html as html_lib
import logging
import re
import time
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup
from recipe_scrapers import scrape_html
from recipe_scrapers._exceptions import RecipeScrapersExceptions
from urllib3.util import Retry

from .normalize import as_list, collapse_spaces
from .public_http import PrivateAddressError, public_session
from .types import RecipeData

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
# Limits of one download, well above any real recipe page
MAX_PAGE_BYTES = 10 * 1024 * 1024
MAX_DOWNLOAD_SECONDS = 30.0


logger = logging.getLogger(__name__)


class ScrapeError(Exception):
    """Base class for the errors of ``scrape``."""


class FetchError(ScrapeError):
    """The page could not be downloaded."""


class NotARecipeError(ScrapeError):
    """The page has no recognizable recipe."""


def _session() -> requests.Session:
    """HTTP session that retries connection errors and transient statuses with backoff."""
    retry = Retry(
        total=2,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    session = public_session(retry)
    session.headers["User-Agent"] = USER_AGENT
    return session


_SESSION = _session()


def fetch_html(url: str, timeout: float) -> str:
    with _SESSION.get(url, timeout=timeout, stream=True) as response:
        response.raise_for_status()
        response._content = _read(response)
    if response.encoding is None or response.encoding.lower() == "iso-8859-1":
        response.encoding = response.apparent_encoding
    return response.text


def _read(response: requests.Response) -> bytes:
    """The body, giving up on one that is too large or that trickles in forever."""
    deadline = time.monotonic() + MAX_DOWNLOAD_SECONDS
    body = bytearray()
    for chunk in response.iter_content(64 * 1024):
        body += chunk
        if len(body) > MAX_PAGE_BYTES:
            raise FetchError(f"page larger than {MAX_PAGE_BYTES} bytes")
        if time.monotonic() > deadline:
            raise FetchError("the download took too long")
    return bytes(body)


def fetch(url: str, *, timeout: float = 15.0) -> str:
    """Downloads the page. Raises ``FetchError``."""
    try:
        return fetch_html(url, timeout)
    except (requests.RequestException, PrivateAddressError) as exc:
        raise FetchError(str(exc)) from exc


class Scraped(NamedTuple):
    data: RecipeData
    html: str
    """The whole page, kept as the source the recipe can be parsed again from."""


def scrape(url: str, *, timeout: float = 15.0) -> Scraped:
    """Downloads the URL and returns the recipe JSON along with the page HTML.

    Raises ``FetchError`` or ``NotARecipeError`` (both ``ScrapeError``).
    """
    html = fetch(url, timeout=timeout)
    return Scraped(parse(html, url), html)


def parse(html: str, url: str) -> RecipeData:
    """Extracts the recipe JSON from a page's HTML, without network access.

    ``url`` is the page address, which recipe-scrapers uses to pick the site's
    scraper. Raises ``NotARecipeError``.
    """
    try:
        scraper = scrape_html(html, org_url=url, supported_only=False)
        data: RecipeData = scraper.to_json()  # type: ignore[no-untyped-call]
    except (RecipeScrapersExceptions, ValueError, AttributeError) as exc:
        raise NotARecipeError(str(exc)) from exc

    if not data.get("title") or not (data.get("ingredients") or data.get("instructions_list")):
        raise NotARecipeError("page without a title, ingredients or instructions")

    schema: dict[str, Any] = getattr(scraper.schema, "data", None) or {}
    categories = [
        c.strip() for c in as_list(schema.get("recipeCategory")) if isinstance(c, str) and c.strip()
    ]
    if categories:
        data["categories"] = categories
    data["image"] = valid_image(data.get("image"))
    clean_texts(data)
    add_sections(data, schema, scraper.soup)
    logger.debug("Scraped %s: %s", url, data["title"])
    return data


def _clean_list(items: Any) -> list[str]:
    cleaned = (_clean_text(i) for i in as_list(items) if isinstance(i, str))
    return [c for c in cleaned if c]


def clean_texts(data: RecipeData) -> None:
    """Removes HTML entities, tags and ``\\xa0`` from the recipe texts, in place.

    Sites publish JSON-LD with ``&#39;``, ``&nbsp;`` or ``<p>`` inside the texts,
    and recipe-scrapers passes them on as they are.
    """
    for key in ("title", "description"):
        if isinstance(data.get(key), str):
            data[key] = _clean_text(data[key])
    for key in ("ingredients", "instructions_list"):
        if key in data:
            data[key] = _clean_list(data[key])
    for group in data.get("ingredient_groups") or []:
        if isinstance(group.get("purpose"), str):
            group["purpose"] = _clean_text(group["purpose"]) or None
        group["ingredients"] = _clean_list(group.get("ingredients"))


_PLACEHOLDER_SEGMENTS = {"", "none", "null", "undefined"}


def valid_image(value: Any) -> str | None:
    """The image URL, or ``None`` when it can't be an image.

    Some sites publish ``og:image`` as the string "None", which recipe-scrapers
    resolves against the page into ``https://site/path/None``.
    """
    if not isinstance(value, str):
        return None
    url: str = value.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    if parts.path.rstrip("/").rsplit("/", 1)[-1].casefold() in _PLACEHOLDER_SEGMENTS:
        return None
    return url


# --- Recipes split into sections ("Para a massa", "Para a cobertura"...) ---


_TAG = re.compile(r"</?[a-zA-Z][^>]*>")


# "*" that could open emphasis ("*Massa*"), and "*" glued to the end of a word ("lid**").
_EMPHASIS_OPEN = re.compile(r"(?:^|\s)\*+\S")
_FOOTNOTE_MARK = re.compile(r"(?<=\w)\*+(?=\W|$)")


def _drop_footnote_marks(text: str) -> str:
    """Removes footnote asterisks ("a lid** over") from a text without emphasis.

    smitten kitchen points steps to notes that aren't on the page.
    """
    if _EMPHASIS_OPEN.search(text):
        return text
    return _FOOTNOTE_MARK.sub("", text)


def _clean_text(text: str) -> str:
    """JSON-LD text without HTML entities (``&#39;``, ``&nbsp;``), tags, footnote
    asterisks or repeated spaces."""
    text = html_lib.unescape(_TAG.sub(" ", html_lib.unescape(text)))
    return collapse_spaces(_drop_footnote_marks(text))


def _norm(text: str) -> str:
    return _clean_text(text).casefold()


def _step_texts(item: Any) -> list[str]:
    """Text of a HowToStep, either directly in ``text`` or nested in ``itemListElement``."""
    if isinstance(item, str):
        text = _clean_text(item)
        return [text] if text else []
    if not isinstance(item, dict):
        return []
    if isinstance(item.get("text"), str) and _clean_text(item["text"]):
        return [_clean_text(item["text"])]
    texts: list[str] = []
    for child in as_list(item.get("itemListElement")):
        texts.extend(_step_texts(child))
    return texts


_GENERIC_STEP_NAME = re.compile(r"^(passo|etapa|step)\s*\d+\s*[:.]?$", re.IGNORECASE)


def _clean_heading(name: Any) -> str | None:
    """Section heading without trailing spaces or colon ("Massa:" → "Massa")."""
    if not isinstance(name, str):
        return None
    return _clean_text(name).rstrip(":").strip() or None


def _step_heading(item: dict[str, Any]) -> str | None:
    """Name of a ``HowToStep`` that works as a section heading.

    TudoGostoso marks the first step of each section with a ``name`` ("Massa",
    "Recheio"...). Many sites fill ``name`` with the start of the step text or
    with "Passo 1"; those don't count.
    """
    name = _clean_heading(item.get("name"))
    if not name:
        return None
    text = _norm(" ".join(_step_texts(item)))
    if _GENERIC_STEP_NAME.match(name) or text.startswith(_norm(name).rstrip(".…")):
        return None
    return name


def schema_sections(schema: dict[str, Any]) -> list[dict[str, Any]]:
    """Instruction sections from schema.org.

    Recognizes ``HowToSection`` and also a ``HowToStep`` with its own ``name``,
    which opens a section with that name. Returns ``[]`` when the recipe has no
    named section.
    """
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for item in as_list(schema.get("recipeInstructions")):
        types = as_list(item.get("@type")) if isinstance(item, dict) else []
        if "HowToSection" in types:
            steps = [t for child in as_list(item.get("itemListElement")) for t in _step_texts(child)]
            name = _clean_heading(item.get("name"))
            if steps:
                sections.append({"name": name, "steps": steps})
            current = None
            continue
        heading = _step_heading(item) if isinstance(item, dict) else None
        if heading or current is None:
            current = {"name": heading, "steps": []}
            sections.append(current)
        current["steps"].extend(_step_texts(item))
    sections = [s for s in sections if s["steps"]]
    if not any(s["name"] for s in sections):
        return []
    return sections


HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "strong", "b", "dt", "legend", "p", "span"}


def group_ingredients(soup: BeautifulSoup, names: list[str], ingredients: list[str]) -> list[dict[str, Any]]:
    """Groups the ingredients by the section heading that precedes them in the HTML.

    Walks the page in order: a heading element whose text is a section name opens
    a group, and each ``<li>`` whose text is a known ingredient joins the open
    group. Returns ``[]`` unless it can split at least two groups.
    """
    wanted = {_norm(n): n for n in names}
    pending: dict[str, list[str]] = {}
    for ing in ingredients:
        pending.setdefault(_norm(ing), []).append(ing)

    groups: dict[str, list[str]] = {}
    current: str | None = None
    for el in soup.find_all(True):
        if el.name in HEADING_TAGS and _norm(el.get_text(" ")) in wanted:
            current = wanted[_norm(el.get_text(" "))]
        elif el.name == "li" and current:
            key = _norm(el.get_text(" "))
            if pending.get(key):
                groups.setdefault(current, []).append(pending[key].pop(0))

    if len(groups) < 2:
        return []
    leftovers = [ing for items in pending.values() for ing in items]
    result: list[dict[str, Any]] = [{"purpose": None, "ingredients": leftovers}] if leftovers else []
    # Keeps the order of the instruction sections
    result += [{"purpose": n, "ingredients": groups[n]} for n in names if n in groups]
    return result


# A whole item in Markdown emphasis ("*Recheio*", "**Massa:**", "_Cobertura_").
_MARKED_HEADING = re.compile(r"^(\*{1,2}|_{1,2})\s*([^*_]+?)\s*:?\s*\1\s*:?$")


def _marked_heading(text: str) -> str | None:
    """The heading of an item that is just an emphasized name, like ``*Recheio*``.

    Ana Maria Braga marks the sections this way inside the flat ingredient and
    instruction lists, with no schema.org section.
    """
    match = _MARKED_HEADING.match(text.strip())
    return _clean_heading(match.group(2)) if match else None


def _split_marked(items: list[str]) -> list[tuple[str | None, list[str]]]:
    """Splits a flat list at the emphasized headings, dropping empty parts."""
    parts: list[tuple[str | None, list[str]]] = [(None, [])]
    for item in items:
        heading = _marked_heading(item)
        if heading:
            parts.append((heading, []))
        else:
            parts[-1][1].append(item)
    return [(name, part) for name, part in parts if part]


def marked_sections(steps: list[str]) -> list[dict[str, Any]]:
    """Instruction sections opened by emphasized headings in the flat list, or ``[]``."""
    parts = _split_marked(steps)
    if not any(name for name, _ in parts):
        return []
    return [{"name": name, "steps": part} for name, part in parts]


def marked_groups(ingredients: list[str]) -> list[dict[str, Any]]:
    """Ingredient groups opened by emphasized headings in the flat list, or ``[]``."""
    parts = _split_marked(ingredients)
    if not any(name for name, _ in parts):
        return []
    return [{"purpose": name, "ingredients": part} for name, part in parts]


def _without_marked_headings(items: list[str]) -> list[str]:
    return [i for i in items if not _marked_heading(i)]


def add_sections(data: RecipeData, schema: dict[str, Any], soup: BeautifulSoup | None) -> None:
    """Adds ``instruction_sections`` and per-section ``ingredient_groups`` to ``data``.

    Sections come from schema.org or, failing that, from emphasized headings in
    the flat lists, which are then removed from those lists.
    """
    steps = data.get("instructions_list") or []
    ingredients = data.get("ingredients") or []
    sections = schema_sections(schema) or marked_sections(steps)
    has_groups = sum(1 for g in data.get("ingredient_groups") or [] if g.get("purpose")) >= 2
    if not has_groups:
        groups = marked_groups(ingredients)
        if groups:
            data["ingredient_groups"] = groups
            has_groups = True
    if "instructions_list" in data:
        data["instructions_list"] = _without_marked_headings(steps)
    if "ingredients" in data:
        data["ingredients"] = _without_marked_headings(ingredients)
    if not sections:
        return
    data["instruction_sections"] = sections

    if has_groups or soup is None or not data.get("ingredients"):
        return
    names = [s["name"] for s in sections if s["name"]]
    groups = group_ingredients(soup, names, data["ingredients"])
    if groups:
        data["ingredient_groups"] = groups
