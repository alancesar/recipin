import json
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

from receitas import scraper
from receitas.app import app

SAMPLE = json.loads((Path(__file__).parent.parent / "sample.json").read_text())
URL = "https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RECEITAS_DB", str(tmp_path / "test.db"))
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
    assert set(body["items"][0]) >= {"id", "category", "image", "site_name", "total_time", "yields"}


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
