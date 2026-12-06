"""Normalization of categories, authors, sites, slugs and search text."""

import pytest

from recipes.normalize import as_list, author_item, categories_of, fold, site_item, slugify


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, []), ("a", ["a"]), (["a", "b"], ["a", "b"]), (0, [0])],
)
def test_as_list(value, expected):
    assert as_list(value) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pão  de Queijo", "pao de queijo"),
        ("  AÇÚCAR\tmascavo ", "acucar mascavo"),
        ("", ""),
    ],
)
def test_fold(text, expected):
    assert fold(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bebidas para brindar", "bebidas-para-brindar"),
        ("Pães & Salgados", "paes-salgados"),
        ("  --Doces!! ", "doces"),
        ("tudogostoso.com.br", "tudogostoso-com-br"),
        ("!!!", ""),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_categories_prefer_the_schema_list():
    data = {"categories": ["Bolos", " bolos ", "Doces"], "category": "Outra"}
    assert categories_of(data) == ["Bolos", "Doces"]


@pytest.mark.parametrize(
    ("author", "expected"),
    [
        ("Maria F. N. Vechi", {"name": "Maria F. N. Vechi", "slug": "maria-f-n-vechi"}),
        ("CLAUDIA  KARAM", {"name": "Claudia Karam", "slug": "claudia-karam"}),
        ("ANA", {"name": "ANA", "slug": "ana"}),  # short all-caps names stay as they are
        (["", "Rita Lobo"], {"name": "Rita Lobo", "slug": "rita-lobo"}),
        ("   ", None),
        (None, None),
        (42, None),
    ],
)
def test_author_item(author, expected):
    assert author_item({"author": author}) == expected


@pytest.mark.parametrize(
    ("site_name", "host", "expected"),
    [
        (
            "Panelinha - Receitas que funcionam",
            "panelinha.com.br",
            {"name": "Panelinha", "slug": "panelinha-com-br"},
        ),
        (
            "Receitas | Nestlé",
            "www.receitasnestle.com.br",
            {"name": "Receitas", "slug": "receitasnestle-com-br"},
        ),
        ("Cozinha \u2014 Blog", "cozinha.blog", {"name": "Cozinha", "slug": "cozinha-blog"}),
        (None, "WWW.Example.com", {"name": "example.com", "slug": "example-com"}),
        (None, None, None),
    ],
)
def test_site_item(site_name, host, expected):
    assert site_item({"site_name": site_name, "host": host}) == expected
