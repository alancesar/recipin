"""HTTP API: creating, listing, filtering and reading recipes."""

import json

import pytest
import requests

from recipes import db, scraper

from conftest import URL


def test_create_and_dedupe(client, sample, scrape_returns):
    scrape_returns(sample)
    r = client.post("/api/recipes", json={"url": URL})
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "Bolo de cenoura"
    assert body["rating"] == 4.7

    r2 = client.post("/api/recipes", json={"url": URL})
    assert r2.status_code == 200
    assert r2.json()["id"] == body["id"]
    assert client.get("/api/recipes").json()["count"] == 1


def test_remove_and_add_again(client, sample, scrape_returns, monkeypatch):
    scrape_returns(sample)
    recipe_id = client.post("/api/recipes", json={"url": URL}).json()["id"]
    assert client.delete(f"/api/recipes/{recipe_id}").status_code == 204
    assert client.get("/api/recipes").json()["count"] == 0
    assert client.get(f"/api/recipes/{recipe_id}").status_code == 404
    assert client.get("/api/categories").json() == []

    r = client.delete(f"/api/recipes/{recipe_id}")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "not_found"

    # still in the catalog: comes back without a download
    monkeypatch.setattr(scraper, "scrape", lambda url: pytest.fail("downloaded again"))
    r = client.post("/api/recipes", json={"url": URL})
    assert r.status_code == 201
    assert r.json()["id"] == recipe_id


def test_other_sites_cannot_read_the_library(client):
    r = client.get("/api/recipes", headers={"Origin": "https://other.example.com"})
    assert "access-control-allow-origin" not in r.headers


def test_create_keeps_the_given_url_when_canonical_is_on_another_site(client, sample, scrape_returns):
    """Epicurious copies point their canonical URL at Bon Appétit."""
    other = "https://www.bonappetit.com/recipe/rice-krispies-treats"
    scrape_returns(sample)
    original_id = client.post("/api/recipes", json={"url": other}).json()["id"]

    url = "https://www.epicurious.com/recipes/food/views/rice-krispies-treats"
    scrape_returns(dict(sample, canonical_url=other))
    r = client.post("/api/recipes", json={"url": url})
    assert r.status_code == 201
    assert r.json()["id"] != original_id

    r2 = client.post("/api/recipes", json={"url": url})
    assert r2.status_code == 200
    assert r2.json()["id"] == r.json()["id"]
    assert client.get("/api/recipes").json()["count"] == 2


def test_create_uses_canonical_on_the_same_site(client, sample, scrape_returns):
    canonical = "https://tudogostoso.com.br/receita/23-bolo-de-cenoura.html"
    scrape_returns(dict(sample, canonical_url=canonical))
    r = client.post("/api/recipes", json={"url": f"{URL}?utm_source=x"})
    assert r.status_code == 201

    r2 = client.post("/api/recipes", json={"url": canonical})
    assert r2.status_code == 200
    assert r2.json()["id"] == r.json()["id"]


def test_create_when_another_request_saved_it_first(client, monkeypatch, sample, scrape_returns):
    """Two requests for the same URL: the other one inserts right before this one."""
    real_insert = db.insert_recipe

    def insert_after_another_request(conn, source_url, data, html):
        other = db.connect()
        try:
            db.save_to_library(other, db.local_user(other)["id"], real_insert(other, source_url, data, html))
        finally:
            other.close()
        return real_insert(conn, source_url, data, html)

    scrape_returns(sample)
    monkeypatch.setattr(db, "insert_recipe", insert_after_another_request)
    r = client.post("/api/recipes", json={"url": URL})
    assert r.status_code == 200
    assert r.json()["title"] == "Bolo de cenoura"
    assert client.get("/api/recipes").json()["count"] == 1


def test_create_stores_the_page(client, fetch_returns):
    ld = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Bolo de cenoura",
        "recipeIngredient": ["3 cenouras"],
        "recipeInstructions": "Bata tudo e asse.",
    }
    html = f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head></html>'
    fetch_returns(html)
    recipe_id = client.post("/api/recipes", json={"url": URL}).json()["id"]
    conn = db.connect()
    try:
        assert db.get_html(conn, recipe_id) == html
    finally:
        conn.close()
    # the page stays out of the API responses
    assert "html" not in client.get(f"/api/recipes/{recipe_id}").json()


def test_list_most_recent_first(client, add):
    for n in range(3):
        add(n, title=f"Receita {n}")

    body = client.get("/api/recipes").json()
    assert body["count"] == 3
    assert [i["title"] for i in body["items"]] == ["Receita 2", "Receita 1", "Receita 0"]
    assert set(body["items"][0]) >= {"id", "categories", "image", "site_name", "total_time", "yields"}


def test_limit_keeps_total_count(client, add):
    for n in range(6):
        add(n, title=f"Receita {n}")
    body = client.get("/api/recipes", params={"limit": 4}).json()
    assert body["count"] == 6
    assert [i["title"] for i in body["items"]] == ["Receita 5", "Receita 4", "Receita 3", "Receita 2"]
    assert client.get("/api/recipes", params={"limit": 0}).status_code == 422


def test_detail_groups(client, sample, scrape_returns):
    scrape_returns(sample)
    recipe_id = client.post("/api/recipes", json={"url": URL}).json()["id"]

    body = client.get(f"/api/recipes/{recipe_id}").json()
    assert body["ingredients_count"] == 10
    assert [(g["name"], len(g["ingredients"])) for g in body["ingredient_groups"]] == [
        ("Massa", 6),
        ("Cobertura", 4),
    ]
    assert [(g["name"], len(g["steps"])) for g in body["instruction_groups"]] == [
        ("Massa", 5),
        ("Cobertura", 2),
    ]
    assert body["host"] == "tudogostoso.com.br"


def test_detail_without_groups(client, sample, scrape_returns):
    scrape_returns(dict(sample, ingredient_groups=[], instructions_list=["Passo 1", "Passo 2"]))
    body = client.post("/api/recipes", json={"url": URL}).json()
    assert body["ingredient_groups"] == [{"name": None, "ingredients": sample["ingredients"]}]
    assert body["instruction_groups"] == [{"name": None, "steps": ["Passo 1", "Passo 2"]}]


def test_not_found(client):
    r = client.get("/api/recipes/999")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "not_found"


def test_invalid_url(client):
    assert client.post("/api/recipes", json={"url": "não é url"}).status_code == 422


def test_page_without_recipe(client, fetch_returns):
    fetch_returns("<html><title>Sobre</title></html>")
    r = client.post("/api/recipes", json={"url": "https://example.com/sobre-nos"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "recipe_not_found"


def test_fetch_failure_hides_internal_error(client, monkeypatch):
    def boom(url, timeout):
        raise requests.ConnectionError("HTTPSConnectionPool(host='example.com')")

    monkeypatch.setattr(scraper, "fetch_html", boom)
    r = client.post("/api/recipes", json={"url": "https://example.com/x"})
    assert r.status_code == 502
    assert r.json()["detail"]["code"] == "fetch_failed"
    assert "HTTPSConnectionPool" not in r.json()["detail"]["message"]


def category_names(categories):
    return [c["name"] for c in categories]


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("Bolos e tortas doces", ["Bolos e tortas doces"]),
        ("Bebidas,Drinques, Happy hour", ["Bebidas", "Drinques", "Happy hour"]),
        ("Carnes,Carnes", ["Carnes"]),
        (None, []),
    ],
)
def test_categories_from_joined_string(client, sample, scrape_returns, category, expected):
    scrape_returns(dict(sample, category=category))
    assert category_names(client.post("/api/recipes", json={"url": URL}).json()["categories"]) == expected
    assert category_names(client.get("/api/recipes").json()["items"][0]["categories"]) == expected


def test_filter_by_category(client, add):
    add(1, title="Bolo", category="Bolos e tortas doces")
    add(2, title="Pão de queijo", category="Pães & Salgados,Lanches")
    add(3, title="Coxinha", category="Lanches")

    def titles(slug):
        return [i["title"] for i in client.get("/api/recipes", params={"category": slug}).json()["items"]]

    assert titles("lanches") == ["Coxinha", "Pão de queijo"]
    assert titles("paes-salgados") == ["Pão de queijo"]
    assert titles("Bolos e tortas doces") == ["Bolo"]  # the name is accepted too
    assert titles("inexistente") == []

    assert client.get("/api/recipes/2").json()["categories"] == [
        {"name": "Pães & Salgados", "slug": "paes-salgados"},
        {"name": "Lanches", "slug": "lanches"},
    ]
    assert client.get("/api/categories").json() == [
        {"name": "Lanches", "slug": "lanches", "count": 2},
        {"name": "Bolos e tortas doces", "slug": "bolos-e-tortas-doces", "count": 1},
        {"name": "Pães & Salgados", "slug": "paes-salgados", "count": 1},
    ]


def test_search_by_title(client, add):
    add(1, title="Pão de queijo mineiro")
    add(2, title="Bolo de cenoura")
    add(3, title="Queijadinha 100%")

    def titles(q):
        return [i["title"] for i in client.get("/api/recipes", params={"q": q}).json()["items"]]

    assert titles("pao") == ["Pão de queijo mineiro"]
    assert titles("PÃO DE") == ["Pão de queijo mineiro"]
    assert titles("queij") == ["Queijadinha 100%", "Pão de queijo mineiro"]
    assert titles("100%") == ["Queijadinha 100%"]
    assert titles("%") == ["Queijadinha 100%"]  # LIKE wildcards are treated as text
    assert titles("_") == []
    assert titles("   ") == ["Queijadinha 100%", "Bolo de cenoura", "Pão de queijo mineiro"]
    assert client.get("/api/recipes", params={"q": "bolo", "category": "lanches"}).json()["count"] == 0


def test_filter_by_author_and_site(client, add):
    add(1, title="Bolo", author="Maria F. N. Vechi")
    add(2, title="Coxinha", author="CLAUDIA MARCIA KARAM")
    add(
        3,
        title="Drinque",
        author="Panelinha",
        site_name="Panelinha - Receitas que funcionam",
        host="panelinha.com.br",
    )

    def titles(**params):
        return [i["title"] for i in client.get("/api/recipes", params=params).json()["items"]]

    assert titles(author="maria-f-n-vechi") == ["Bolo"]
    assert titles(author="Claudia Márcia Karam") == ["Coxinha"]  # the name is accepted too
    assert titles(site="tudogostoso-com-br") == ["Coxinha", "Bolo"]
    assert titles(site="panelinha-com-br") == ["Drinque"]
    assert titles(site="panelinha-com-br", author="panelinha") == ["Drinque"]

    item = client.get("/api/recipes", params={"author": "panelinha"}).json()["items"][0]
    assert item["author"] == {"name": "Panelinha", "slug": "panelinha"}
    assert item["site"] == {"name": "Panelinha", "slug": "panelinha-com-br"}

    detail = client.get("/api/recipes/2").json()
    assert detail["author"] == {"name": "Claudia Marcia Karam", "slug": "claudia-marcia-karam"}
    assert detail["site"] == {"name": "TudoGostoso", "slug": "tudogostoso-com-br"}

    assert client.get("/api/sites").json() == [
        {"name": "TudoGostoso", "slug": "tudogostoso-com-br", "count": 2},
        {"name": "Panelinha", "slug": "panelinha-com-br", "count": 1},
    ]
    assert [a["slug"] for a in client.get("/api/authors").json()] == [
        "claudia-marcia-karam",
        "maria-f-n-vechi",
        "panelinha",
    ]
