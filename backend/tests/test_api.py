import json
import sqlite3
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

from recipes import db, scraper
from recipes.app import app
from recipes.config import get_settings

SAMPLE = json.loads((Path(__file__).parent.parent / "sample.json").read_text())
URL = "https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"


@pytest.fixture
def use_db(monkeypatch):
    """Points the settings at a database file."""

    def use(path):
        monkeypatch.setenv("RECIPES_DB", str(path))
        get_settings.cache_clear()

    yield use
    get_settings.cache_clear()


@pytest.fixture
def client(tmp_path, use_db):
    use_db(tmp_path / "test.db")
    with TestClient(app) as c:
        yield c


def fake_scrape(data):
    return lambda url, **_: dict(data, canonical_url=data.get("canonical_url", url))


def test_create_and_dedupe(client, monkeypatch):
    monkeypatch.setattr(scraper, "scrape", fake_scrape(SAMPLE))
    r = client.post("/recipes", json={"url": URL})
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "Bolo de cenoura"
    assert body["rating"] == 4.7

    r2 = client.post("/recipes", json={"url": URL})
    assert r2.status_code == 200
    assert r2.json()["id"] == body["id"]
    assert client.get("/recipes").json()["count"] == 1


def test_list_most_recent_first(client, monkeypatch):
    for i in range(3):
        data = dict(SAMPLE, title=f"Receita {i}", canonical_url=f"https://x.com/{i}")
        monkeypatch.setattr(scraper, "scrape", fake_scrape(data))
        assert client.post("/recipes", json={"url": f"https://x.com/{i}"}).status_code == 201

    body = client.get("/recipes").json()
    assert body["count"] == 3
    assert [i["title"] for i in body["items"]] == ["Receita 2", "Receita 1", "Receita 0"]
    assert set(body["items"][0]) >= {"id", "categories", "image", "site_name", "total_time", "yields"}


def test_detail_groups(client, monkeypatch):
    monkeypatch.setattr(scraper, "scrape", fake_scrape(SAMPLE))
    recipe_id = client.post("/recipes", json={"url": URL}).json()["id"]

    body = client.get(f"/recipes/{recipe_id}").json()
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


def test_detail_without_groups(client, monkeypatch):
    data = dict(SAMPLE, ingredient_groups=[], instructions_list=["Passo 1", "Passo 2"])
    monkeypatch.setattr(scraper, "scrape", fake_scrape(data))
    body = client.post("/recipes", json={"url": URL}).json()
    assert body["ingredient_groups"] == [{"name": None, "ingredients": SAMPLE["ingredients"]}]
    assert body["instruction_groups"] == [{"name": None, "steps": ["Passo 1", "Passo 2"]}]


def test_not_found(client):
    r = client.get("/recipes/999")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "not_found"


def test_page_without_recipe(client, monkeypatch):
    monkeypatch.setattr(scraper, "fetch_html", lambda url, timeout: "<html><title>Sobre</title></html>")
    r = client.post("/recipes", json={"url": "https://example.com/sobre-nos"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "recipe_not_found"


def test_fetch_failure(client, monkeypatch):
    def boom(url, timeout):
        raise requests.ConnectionError("falhou")

    monkeypatch.setattr(scraper, "fetch_html", boom)
    r = client.post("/recipes", json={"url": "https://example.com/x"})
    assert r.status_code == 502
    assert r.json()["detail"]["code"] == "fetch_failed"


def test_invalid_url(client):
    assert client.post("/recipes", json={"url": "não é url"}).status_code == 422


# --- Recipes with sections (sample-2.json: Panelinha's JSON-LD) ---

PANELINHA_URL = "https://panelinha.com.br/receita/drinque-de-sidra-com-flor-de-laranja"
SECTIONS_LD = json.loads((Path(__file__).parent.parent / "sample-2.json").read_text())["blocks"][0]["data"]


def sections_html() -> str:
    """Minimal page in Panelinha's format: JSON-LD plus one block per section."""
    blocks = [
        ("PARA O GELO DE LARANJA", ["2 laranjas-baía"]),
        ("PARA O DRINQUE", ["1 garrafa de sidra bem gelada (660 ml)", "5 cubos do gelo de laranja"]),
    ]
    body = "".join(
        f"<div><h3>{name}</h3><h5>Ingredientes</h5><ul>{''.join(f'<li> {i} </li>' for i in items)}</ul></div>"
        for name, items in blocks
    )
    ld = json.dumps(SECTIONS_LD, ensure_ascii=False)
    return f'<html><head><script type="application/ld+json">{ld}</script></head><body>{body}</body></html>'


def test_recipe_with_sections(client, monkeypatch):
    monkeypatch.setattr(scraper, "fetch_html", lambda url, timeout: sections_html())
    body = client.post("/recipes", json={"url": PANELINHA_URL}).json()

    assert body["title"] == "Drinque de sidra com flor de laranja"
    assert [c["name"] for c in body["categories"]] == [
        "Bebidas",
        "Drinques",
        "Happy hour",
        "Bebidas para brindar",
    ]
    assert body["ingredient_groups"] == [
        {"name": "PARA O GELO DE LARANJA", "ingredients": ["2 laranjas-baía"]},
        {
            "name": "PARA O DRINQUE",
            "ingredients": ["1 garrafa de sidra bem gelada (660 ml)", "5 cubos do gelo de laranja"],
        },
    ]
    assert [(g["name"], len(g["steps"])) for g in body["instruction_groups"]] == [
        ("PARA O GELO DE LARANJA", 5),
        ("PARA O DRINQUE", 2),
    ]
    # section headings must not show up as steps
    steps = [s for g in body["instruction_groups"] for s in g["steps"]]
    assert "PARA O DRINQUE" not in steps


def test_sections_without_html_headings_keep_single_ingredient_group(client, monkeypatch):
    ld = json.dumps(SECTIONS_LD, ensure_ascii=False)
    html = f'<html><head><script type="application/ld+json">{ld}</script></head><body></body></html>'
    monkeypatch.setattr(scraper, "fetch_html", lambda url, timeout: html)
    body = client.post("/recipes", json={"url": PANELINHA_URL}).json()

    assert [g["name"] for g in body["ingredient_groups"]] == [None]
    assert [g["name"] for g in body["instruction_groups"]] == ["PARA O GELO DE LARANJA", "PARA O DRINQUE"]


# --- TudoGostoso: the section heading comes in the first HowToStep's ``name`` ---

TUDOGOSTOSO_URL = "https://www.tudogostoso.com.br/receita/760-panqueca-de-carne-moida.html"


def step(text: str, name: str | None = None) -> dict:
    return {"@type": "HowToStep", "text": text} | ({"name": name} if name else {})


def tudogostoso_html() -> str:
    ld = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Panqueca de carne moída",
        "recipeIngredient": ["2 ovos", "300 g de carne moída"],
        "recipeInstructions": [
            step("Bata no liquidificador os ovos e o leite.", "Massa"),
            step("Frite a massa dos dois lados."),
            step("Doure a cebola e acrescente a carne.", "Recheio:"),
            step("Recheie as panquecas e enrole.", "Montagem"),
        ],
    }
    return (
        f'<html><head><script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script></head>'
        "<body><ul><li>2 ovos</li><li>300 g de carne moída</li></ul>"
        '<h3 class="recipe-steps-title">Massa</h3></body></html>'
    )


def test_named_steps_open_sections(client, monkeypatch):
    monkeypatch.setattr(scraper, "fetch_html", lambda url, timeout: tudogostoso_html())
    body = client.post("/recipes", json={"url": TUDOGOSTOSO_URL}).json()

    assert body["instruction_groups"] == [
        {
            "name": "Massa",
            "steps": ["Bata no liquidificador os ovos e o leite.", "Frite a massa dos dois lados."],
        },
        {"name": "Recheio", "steps": ["Doure a cebola e acrescente a carne."]},
        {"name": "Montagem", "steps": ["Recheie as panquecas e enrole."]},
    ]
    # the site doesn't split ingredients by section
    assert [g["name"] for g in body["ingredient_groups"]] == [None]


def test_step_names_that_are_not_headings():
    schema = {
        "recipeInstructions": [
            step("Preaqueça o forno a 180 °C.", "Preaqueça o forno"),
            step("Misture tudo.", "Passo 2"),
            step("Asse por 40 minutos.", "Asse por 40 minutos."),
        ]
    }
    assert scraper.schema_sections(schema) == []


def test_section_texts_without_html_entities():
    schema = {
        "recipeInstructions": [
            {
                "@type": "HowToSection",
                "name": "Crust&nbsp;",
                "itemListElement": [
                    step("Don&#39;t let it go soggy.&nbsp;Bake it."),
                    step("<p>It won&#039;t split.\xa0 Stir.</p>"),
                ],
            }
        ]
    }
    assert scraper.schema_sections(schema) == [
        {"name": "Crust", "steps": ["Don't let it go soggy. Bake it.", "It won't split. Stir."]}
    ]


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("Bolos e tortas doces", ["Bolos e tortas doces"]),
        ("Bebidas,Drinques, Happy hour", ["Bebidas", "Drinques", "Happy hour"]),
        ("Carnes,Carnes", ["Carnes"]),
        (None, []),
    ],
)
def test_categories_from_joined_string(client, monkeypatch, category, expected):
    monkeypatch.setattr(scraper, "scrape", fake_scrape(dict(SAMPLE, category=category)))
    names = lambda cats: [c["name"] for c in cats]  # noqa: E731
    assert names(client.post("/recipes", json={"url": URL}).json()["categories"]) == expected
    assert names(client.get("/recipes").json()["items"][0]["categories"]) == expected


def add(client, monkeypatch, n: int, **fields) -> int:
    data = dict(SAMPLE, canonical_url=f"https://x.com/{n}", **fields)
    monkeypatch.setattr(scraper, "scrape", fake_scrape(data))
    return client.post("/recipes", json={"url": f"https://x.com/{n}"}).json()["id"]


def test_filter_by_category(client, monkeypatch):
    add(client, monkeypatch, 1, title="Bolo", category="Bolos e tortas doces")
    add(client, monkeypatch, 2, title="Pão de queijo", category="Pães & Salgados,Lanches")
    add(client, monkeypatch, 3, title="Coxinha", category="Lanches")

    def titles(slug):
        return [i["title"] for i in client.get("/recipes", params={"category": slug}).json()["items"]]

    assert titles("lanches") == ["Coxinha", "Pão de queijo"]
    assert titles("paes-salgados") == ["Pão de queijo"]
    assert titles("Bolos e tortas doces") == ["Bolo"]  # the name is accepted too
    assert titles("inexistente") == []

    assert client.get("/recipes/2").json()["categories"] == [
        {"name": "Pães & Salgados", "slug": "paes-salgados"},
        {"name": "Lanches", "slug": "lanches"},
    ]
    assert client.get("/categories").json() == [
        {"name": "Lanches", "slug": "lanches", "count": 2},
        {"name": "Bolos e tortas doces", "slug": "bolos-e-tortas-doces", "count": 1},
        {"name": "Pães & Salgados", "slug": "paes-salgados", "count": 1},
    ]


def test_migrates_old_database(tmp_path, use_db):
    """Databases created before the derived columns get them, filled in."""
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        "CREATE TABLE recipes (id INTEGER PRIMARY KEY AUTOINCREMENT, source_url TEXT NOT NULL UNIQUE,"
        " data TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')));"
    )
    old.execute(
        "INSERT INTO recipes (source_url, data) VALUES (?, ?)",
        (URL, json.dumps(dict(SAMPLE, category="Carnes,Carnes"))),
    )
    old.commit()
    old.close()

    use_db(path)
    with TestClient(app) as c:
        assert c.get("/recipes", params={"category": "carnes"}).json()["count"] == 1


def test_search_by_title(client, monkeypatch):
    add(client, monkeypatch, 1, title="Pão de queijo mineiro")
    add(client, monkeypatch, 2, title="Bolo de cenoura")
    add(client, monkeypatch, 3, title="Queijadinha 100%")

    def titles(q):
        return [i["title"] for i in client.get("/recipes", params={"q": q}).json()["items"]]

    assert titles("pao") == ["Pão de queijo mineiro"]
    assert titles("PÃO DE") == ["Pão de queijo mineiro"]
    assert titles("queij") == ["Queijadinha 100%", "Pão de queijo mineiro"]
    assert titles("100%") == ["Queijadinha 100%"]
    assert titles("%") == ["Queijadinha 100%"]  # LIKE wildcards are treated as text
    assert titles("_") == []
    assert titles("   ") == ["Queijadinha 100%", "Bolo de cenoura", "Pão de queijo mineiro"]
    assert client.get("/recipes", params={"q": "bolo", "category": "lanches"}).json()["count"] == 0


def test_filter_by_author_and_site(client, monkeypatch):
    add(client, monkeypatch, 1, title="Bolo", author="Maria F. N. Vechi")
    add(client, monkeypatch, 2, title="Coxinha", author="CLAUDIA MARCIA KARAM")
    add(
        client,
        monkeypatch,
        3,
        title="Drinque",
        author="Panelinha",
        site_name="Panelinha - Receitas que funcionam",
        host="panelinha.com.br",
    )

    def titles(**params):
        return [i["title"] for i in client.get("/recipes", params=params).json()["items"]]

    assert titles(author="maria-f-n-vechi") == ["Bolo"]
    assert titles(author="Claudia Márcia Karam") == ["Coxinha"]  # the name is accepted too
    assert titles(site="tudogostoso-com-br") == ["Coxinha", "Bolo"]
    assert titles(site="panelinha-com-br") == ["Drinque"]
    assert titles(site="panelinha-com-br", author="panelinha") == ["Drinque"]

    item = client.get("/recipes", params={"author": "panelinha"}).json()["items"][0]
    assert item["author"] == {"name": "Panelinha", "slug": "panelinha"}
    assert item["site"] == {"name": "Panelinha", "slug": "panelinha-com-br"}

    detail = client.get("/recipes/2").json()
    assert detail["author"] == {"name": "Claudia Marcia Karam", "slug": "claudia-marcia-karam"}
    assert detail["site"] == {"name": "TudoGostoso", "slug": "tudogostoso-com-br"}

    assert client.get("/sites").json() == [
        {"name": "TudoGostoso", "slug": "tudogostoso-com-br", "count": 2},
        {"name": "Panelinha", "slug": "panelinha-com-br", "count": 1},
    ]
    assert [a["slug"] for a in client.get("/authors").json()] == [
        "claudia-marcia-karam",
        "maria-f-n-vechi",
        "panelinha",
    ]


def test_limit_keeps_total_count(client, monkeypatch):
    for n in range(6):
        add(client, monkeypatch, n, title=f"Receita {n}")
    body = client.get("/recipes", params={"limit": 4}).json()
    assert body["count"] == 6
    assert [i["title"] for i in body["items"]] == ["Receita 5", "Receita 4", "Receita 3", "Receita 2"]
    assert client.get("/recipes", params={"limit": 0}).status_code == 422


def test_fetch_failure_hides_internal_error(client, monkeypatch):
    def boom(url, timeout):
        raise requests.ConnectionError("HTTPSConnectionPool(host='example.com')")

    monkeypatch.setattr(scraper, "fetch_html", boom)
    detail = client.post("/recipes", json={"url": "https://example.com/x"}).json()["detail"]
    assert "HTTPSConnectionPool" not in detail["message"]


def test_create_when_another_request_saved_it_first(client, monkeypatch):
    """Two requests for the same URL: the other one inserts right before this one."""
    real_insert = db.insert_recipe

    def insert_after_another_request(conn, source_url, data):
        other = db.connect()
        try:
            real_insert(other, source_url, data)
        finally:
            other.close()
        return real_insert(conn, source_url, data)

    monkeypatch.setattr(scraper, "scrape", fake_scrape(SAMPLE))
    monkeypatch.setattr(db, "insert_recipe", insert_after_another_request)
    r = client.post("/recipes", json={"url": URL})
    assert r.status_code == 200
    assert r.json()["title"] == "Bolo de cenoura"
    assert client.get("/recipes").json()["count"] == 1


def test_init_db_closes_its_connection(tmp_path, monkeypatch, use_db):
    use_db(tmp_path / "test.db")
    opened: list[sqlite3.Connection] = []
    real_connect = db.connect

    def tracking_connect():
        conn = real_connect()
        opened.append(conn)
        return conn

    monkeypatch.setattr(db, "connect", tracking_connect)
    db.init_db()
    assert opened
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")


def test_fetch_retries_transient_errors():
    adapter = scraper._SESSION.get_adapter("https://example.com")
    retry = adapter.max_retries
    assert retry.total == 2
    assert 503 in retry.status_forcelist
