"""Download de páginas e extração de receitas com recipe-scrapers."""

from __future__ import annotations

import html as html_lib
import re

import requests
from bs4 import BeautifulSoup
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
        scraper = scrape_html(html, org_url=url, supported_only=False)
        data = scraper.to_json()
    except (RecipeScrapersExceptions, ValueError, AttributeError) as exc:
        raise NotARecipeError(str(exc)) from exc

    if not data.get("title") or not (data.get("ingredients") or data.get("instructions_list")):
        raise NotARecipeError("página sem título, ingredientes ou modo de preparo")

    schema = getattr(scraper.schema, "data", None) or {}
    categories = [c.strip() for c in _as_list(schema.get("recipeCategory")) if isinstance(c, str) and c.strip()]
    if categories:
        data["categories"] = categories
    add_sections(data, schema, scraper.soup)
    return data


# --- Receitas divididas em seções ("Para a massa", "Para a cobertura"...) ---


_TAG = re.compile(r"</?[a-zA-Z][^>]*>")


def _clean_text(text: str) -> str:
    """Texto do JSON-LD sem entidades HTML (``&#39;``, ``&nbsp;``), tags nem espaços repetidos."""
    text = html_lib.unescape(_TAG.sub(" ", html_lib.unescape(text)))
    return re.sub(r"\s+", " ", text).strip()


def _norm(text: str) -> str:
    return _clean_text(text).casefold()


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _step_texts(item) -> list[str]:
    """Texto de um HowToStep, que pode vir direto em ``text`` ou aninhado em ``itemListElement``."""
    if isinstance(item, str):
        text = _clean_text(item)
        return [text] if text else []
    if not isinstance(item, dict):
        return []
    if isinstance(item.get("text"), str) and _clean_text(item["text"]):
        return [_clean_text(item["text"])]
    texts: list[str] = []
    for child in _as_list(item.get("itemListElement")):
        texts.extend(_step_texts(child))
    return texts


_GENERIC_STEP_NAME = re.compile(r"^(passo|etapa|step)\s*\d+\s*[:.]?$", re.IGNORECASE)


def _clean_heading(name) -> str | None:
    """Título de seção sem espaços nem dois-pontos no fim ("Massa:" → "Massa")."""
    if not isinstance(name, str):
        return None
    return _clean_text(name).rstrip(":").strip() or None


def _step_heading(item: dict) -> str | None:
    """Nome de um ``HowToStep`` que funciona como título de seção.

    O TudoGostoso marca o primeiro passo de cada seção com ``name`` ("Massa",
    "Recheio"...). Muitos sites preenchem ``name`` com o começo do próprio texto
    ou com "Passo 1"; esses não contam.
    """
    name = _clean_heading(item.get("name"))
    if not name:
        return None
    text = _norm(" ".join(_step_texts(item)))
    if _GENERIC_STEP_NAME.match(name) or text.startswith(_norm(name).rstrip(".…")):
        return None
    return name


def schema_sections(schema: dict) -> list[dict]:
    """Seções do modo de preparo a partir do schema.org.

    Reconhece ``HowToSection`` e também ``HowToStep`` com ``name`` próprio, que
    abre uma seção com aquele nome. Devolve ``[]`` quando a receita não tem pelo
    menos uma seção com nome.
    """
    sections: list[dict] = []
    current: dict | None = None
    for item in _as_list(schema.get("recipeInstructions")):
        types = _as_list(item.get("@type")) if isinstance(item, dict) else []
        if "HowToSection" in types:
            steps = [t for child in _as_list(item.get("itemListElement")) for t in _step_texts(child)]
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


def group_ingredients(soup: BeautifulSoup, names: list[str], ingredients: list[str]) -> list[dict]:
    """Agrupa os ingredientes pelo título de seção que aparece antes deles no HTML.

    Percorre a página em ordem: um elemento de título cujo texto é o nome de uma
    seção abre o grupo, e cada ``<li>`` cujo texto é um ingrediente conhecido entra
    no grupo aberto. Devolve ``[]`` se não conseguir separar ao menos dois grupos.
    """
    wanted = {_norm(n): n for n in names}
    pending = {}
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
    result = [{"purpose": None, "ingredients": leftovers}] if leftovers else []
    # Mantém a ordem das seções do modo de preparo
    result += [{"purpose": n, "ingredients": groups[n]} for n in names if n in groups]
    return result


def add_sections(data: dict, schema: dict, soup: BeautifulSoup | None) -> None:
    """Completa ``data`` com ``instruction_sections`` e ``ingredient_groups`` por seção."""
    sections = schema_sections(schema)
    if not sections:
        return
    data["instruction_sections"] = sections

    has_groups = sum(1 for g in data.get("ingredient_groups") or [] if g.get("purpose")) >= 2
    if has_groups or soup is None or not data.get("ingredients"):
        return
    names = [s["name"] for s in sections if s["name"]]
    groups = group_ingredients(soup, names, data["ingredients"])
    if groups:
        data["ingredient_groups"] = groups
