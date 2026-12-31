"""Login through OpenID Connect and one library per person."""

import json
import time
from contextlib import closing
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import ValidationError

from recipes import db, scraper
from recipes.app import app
from recipes.auth import FAILED_LOGIN_PATH
from recipes.config import Settings, get_settings
from recipes.deps import SESSION_COOKIE

from conftest import PAGE, URL

ISSUER = "https://id.example.com"
PUBLIC_URL = "https://recipes.example.com"
FAILED = f"{PUBLIC_URL}{FAILED_LOGIN_PATH}"


class FakeProvider:
    """Answers the provider's HTTP endpoints, signing real ID tokens."""

    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.signing_key = self.key
        self.claims = {}
        self.token_request = {}
        self.down = False

    def request(self, method, url, *, timeout, data=None):
        if self.down:
            raise requests.ConnectionError("offline")
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        body = {
            f"{ISSUER}/.well-known/openid-configuration": lambda: {
                "issuer": ISSUER,
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/api/oidc/token",
                "jwks_uri": f"{ISSUER}/.well-known/jwks.json",
            },
            f"{ISSUER}/.well-known/jwks.json": lambda: {"keys": [{**jwk, "kid": "k1", "alg": "RS256"}]},
            f"{ISSUER}/api/oidc/token": lambda: self._token(data),
        }[url]()
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(body).encode()
        return response

    def _token(self, data):
        self.token_request = data
        token = jwt.encode(self.claims, self.signing_key, algorithm="RS256", headers={"kid": "k1"})
        return {"access_token": "x", "id_token": token}


@pytest.fixture
def provider(monkeypatch):
    fake = FakeProvider()
    monkeypatch.setattr(requests, "request", fake.request)
    return fake


@pytest.fixture
def server(tmp_path, use_db, monkeypatch, provider):
    """The app with login configured; returns a function that opens another browser."""
    monkeypatch.setenv("RECIPES_OIDC_ISSUER", f"{ISSUER}/")
    monkeypatch.setenv("RECIPES_OIDC_CLIENT_ID", "recipin")
    monkeypatch.setenv("RECIPES_OIDC_CLIENT_SECRET", "s3cret")
    monkeypatch.setenv("RECIPES_PUBLIC_URL", f"{PUBLIC_URL}/")
    use_db(tmp_path / "test.db")
    db.init_db()
    return lambda: TestClient(app, base_url=PUBLIC_URL, follow_redirects=False)


def start(browser):
    """Starts a login and returns the parameters sent to the provider."""
    r = browser.get("/api/auth/login")
    assert r.status_code == 302
    assert r.headers["location"].startswith(f"{ISSUER}/authorize?")
    return {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}


def claims(sent, sub, **changes):
    now = int(time.time())
    base = {"iss": ISSUER, "aud": "recipin", "sub": sub, "iat": now, "exp": now + 60, "nonce": sent["nonce"]}
    return {**base, **changes}


def login(browser, provider, sub, **changes):
    sent = start(browser)
    provider.claims = claims(sent, sub, **changes)
    return browser.get("/api/auth/callback", params={"code": "abc", "state": sent["state"]})


def titles(browser):
    return [i["title"] for i in browser.get("/api/recipes").json()["items"]]


def test_local_mode_needs_no_login(client):
    me = client.get("/api/auth/me").json()
    assert me == {"id": me["id"], "name": None, "email": None, "picture": None, "login_enabled": False}
    assert client.get("/api/auth/login").status_code == 404


def test_local_user_chooses_a_name(client):
    r = client.put("/api/auth/me", json={"name": "  Ana Souza "})
    assert r.status_code == 200
    assert r.json()["name"] == "Ana Souza"
    assert client.get("/api/auth/me").json() == r.json()


@pytest.mark.parametrize("name", ["", "   ", "a" * 81, "a\x00b", None])
def test_rejects_invalid_names(client, name):
    assert client.put("/api/auth/me", json={"name": name}).status_code == 422
    assert client.get("/api/auth/me").json()["name"] is None


def test_name_comes_from_the_provider_with_login_on(server, provider):
    browser = server()
    assert browser.put("/api/auth/me", json={"name": "Bia"}).status_code == 401
    login(browser, provider, "ana", name="Ana")
    assert browser.put("/api/auth/me", json={"name": "Bia"}).status_code == 409
    assert browser.get("/api/auth/me").json()["name"] == "Ana"


@pytest.mark.parametrize("path", ["/recipes", "/recipes/1", "/categories", "/authors", "/sites", "/auth/me"])
def test_reading_needs_login(server, path):
    r = server().get(f"/api{path}")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "unauthenticated"


def test_importing_needs_login(server, monkeypatch):
    monkeypatch.setattr(scraper, "scrape", lambda url: pytest.fail("downloaded without login"))
    assert server().post("/api/recipes", json={"url": URL}).status_code == 401


def test_health_needs_no_login(server):
    assert server().get("/api/health").status_code == 200


def test_login_and_logout(server, provider):
    browser = server()
    r = login(browser, provider, "ana", name="Ana", email="ana@example.com")
    assert r.headers["location"] == f"{PUBLIC_URL}/"
    cookie = next(c for c in r.headers.get_list("set-cookie") if c.startswith(SESSION_COOKIE))
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
    assert provider.token_request["client_secret"] == "s3cret"
    assert provider.token_request["redirect_uri"] == f"{PUBLIC_URL}/api/auth/callback"
    me = browser.get("/api/auth/me").json()
    assert me == {
        "id": me["id"],
        "name": "Ana",
        "email": "ana@example.com",
        "picture": None,
        "login_enabled": True,
    }

    token = browser.cookies[SESSION_COOKIE]
    assert browser.post("/api/auth/logout").status_code == 204
    assert browser.get("/api/auth/me").status_code == 401
    # the session itself is gone, not only the cookie
    other = server()
    other.cookies.set(SESSION_COOKIE, token)
    assert other.get("/api/auth/me").status_code == 401


def test_expired_session(server, provider):
    browser = server()
    login(browser, provider, "ana")
    conn = db.connect()
    with conn.transaction():
        conn.execute("UPDATE sessions SET expires_at = '2020-01-01T00:00:00+00:00'")
    conn.close()
    assert browser.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize(
    "changes",
    [
        {"nonce": "other"},
        {"aud": "another-app"},
        {"aud": ["recipin", "another-app"], "azp": "another-app"},
        {"iss": "https://evil.example.com"},
        {"exp": 1},
    ],
)
def test_rejects_untrusted_tokens(server, provider, changes):
    browser = server()
    assert login(browser, provider, "ana", **changes).headers["location"] == FAILED
    assert browser.get("/api/auth/me").status_code == 401


def test_rejects_a_token_signed_with_another_key(server, provider):
    provider.signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert login(server(), provider, "ana").headers["location"] == FAILED


def test_rejects_a_callback_from_another_login(server, provider):
    browser, other = server(), server()
    sent = start(browser)
    provider.claims = claims(sent, "ana")
    params = {"code": "abc", "state": sent["state"]}
    assert other.get("/api/auth/callback", params=params).headers["location"] == FAILED
    assert browser.get("/api/auth/callback", params={**params, "state": "é"}).headers["location"] == FAILED
    assert provider.token_request == {}


def test_provider_errors_go_back_to_the_app(server, provider):
    browser = server()
    params = {"error": "access_denied", "state": start(browser)["state"]}
    assert browser.get("/api/auth/callback", params=params).headers["location"] == FAILED
    provider.down = True
    assert browser.get("/api/auth/login").headers["location"] == FAILED


def test_picture_follows_the_provider(server, provider):
    picture = f"{ISSUER}/api/users/1/profile-picture.png"
    browser = server()
    login(browser, provider, "ana", picture=picture)
    assert browser.get("/api/auth/me").json()["picture"] == picture
    login(browser, provider, "ana")
    assert browser.get("/api/auth/me").json()["picture"] is None


@pytest.mark.parametrize("picture", ["", "javascript:alert(1)", "/photo.png", "http://[", 42])
def test_ignores_pictures_that_are_not_web_addresses(server, provider, picture):
    browser = server()
    login(browser, provider, "ana", picture=picture)
    assert browser.get("/api/auth/me").json()["picture"] is None


def test_adds_the_picture_to_an_older_database(server, provider):
    with closing(db.connect()) as conn, conn.transaction():
        conn.execute("ALTER TABLE users DROP COLUMN picture")
    db.init_db()
    browser = server()
    login(browser, provider, "ana", picture="https://id.example.com/ana.png")
    assert browser.get("/api/auth/me").json()["picture"] == "https://id.example.com/ana.png"


def test_each_person_has_a_library_and_imports_are_reused(
    server, provider, sample, scrape_returns, monkeypatch
):
    ana, bia = server(), server()
    login(ana, provider, "ana")
    login(bia, provider, "bia")
    scrape_returns(sample)
    r = ana.post("/api/recipes", json={"url": URL})
    assert r.status_code == 201
    recipe_id = r.json()["id"]

    assert titles(bia) == []
    assert bia.get(f"/api/recipes/{recipe_id}").status_code == 404
    for facet in ("categories", "authors", "sites"):
        assert bia.get(f"/api/{facet}").json() == []
        assert len(ana.get(f"/api/{facet}").json()) == 1

    monkeypatch.setattr(scraper, "scrape", lambda url: pytest.fail("downloaded again"))
    r = bia.post("/api/recipes", json={"url": URL})
    assert (r.status_code, r.json()["id"]) == (201, recipe_id)
    assert bia.post("/api/recipes", json={"url": URL}).status_code == 200
    assert titles(bia) == titles(ana) == ["Bolo de cenoura"]


def test_removing_a_recipe_keeps_it_in_other_libraries(server, provider, sample, scrape_returns):
    ana, bia, caio = server(), server(), server()
    for browser, subject in ((ana, "ana"), (bia, "bia"), (caio, "caio")):
        login(browser, provider, subject)
    scrape_returns(sample)
    recipe_id = ana.post("/api/recipes", json={"url": URL}).json()["id"]
    bia.post("/api/recipes", json={"url": URL})

    assert server().delete(f"/api/recipes/{recipe_id}").status_code == 401
    assert caio.delete(f"/api/recipes/{recipe_id}").status_code == 404
    assert ana.delete(f"/api/recipes/{recipe_id}").status_code == 204
    assert titles(ana) == []
    assert len(titles(bia)) == 1


def test_first_account_takes_over_the_local_library(server, provider, sample):
    conn = db.connect()
    recipe_id = db.insert_recipe(conn, URL, sample, PAGE)
    db.save_to_library(conn, db.local_user(conn)["id"], recipe_id)
    ana, bia = server(), server()
    login(ana, provider, "ana")
    login(bia, provider, "bia")
    assert titles(ana) == ["Bolo de cenoura"]
    assert titles(bia) == []

    # What is saved after going back to local mode isn't handed to the next account.
    local = db.local_user(conn)
    db.save_to_library(conn, local["id"], recipe_id)
    conn.close()
    carla = server()
    login(carla, provider, "carla")
    assert titles(carla) == []
    login(ana, provider, "ana", name="Ana Maria")
    assert titles(ana) == ["Bolo de cenoura"]
    assert ana.get("/api/auth/me").json()["name"] == "Ana Maria"


def test_incomplete_login_settings_stop_the_server(monkeypatch):
    monkeypatch.setenv("RECIPES_OIDC_ISSUER", ISSUER)
    with pytest.raises(ValidationError, match="RECIPES_OIDC_CLIENT_ID, RECIPES_PUBLIC_URL"):
        Settings()


def test_blank_login_settings_mean_local_mode(monkeypatch):
    for name in ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET", "PUBLIC_URL"):
        monkeypatch.setenv(f"RECIPES_{name}", "")
    assert Settings().oidc is None
    get_settings.cache_clear()
