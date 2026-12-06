"""Download de páginas e extração de receitas com recipe-scrapers."""

from __future__ import annotations

import requests
from recipe_scrapers import scrape_html
from recipe_scrapers._exceptions import RecipeScrapersExceptions

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


class FetchError(Exception):
    """Não foi possível baixar a página."""


class NotARecipeError(Exception):
    """A página não contém uma receita reconhecível."""


def fetch_html(url: str, timeout: float) -> str:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    response.raise_for_status()
    if response.encoding is None or response.encoding.lower() == "iso-8859-1":
        response.encoding = response.apparent_encoding
    return response.text


def scrape(url: str, *, timeout: float = 15.0) -> dict:
    """Baixa a URL e devolve o JSON da receita.

    Levanta ``FetchError`` ou ``NotARecipeError``.
    """
    try:
        html = fetch_html(url, timeout)
    except requests.RequestException as exc:
        raise FetchError(str(exc)) from exc

    try:
        data = scrape_html(html, org_url=url, supported_only=False).to_json()
    except (RecipeScrapersExceptions, ValueError, AttributeError) as exc:
        raise NotARecipeError(str(exc)) from exc

    if not data.get("title") or not (data.get("ingredients") or data.get("instructions_list")):
        raise NotARecipeError("página sem título, ingredientes ou modo de preparo")
    return data
