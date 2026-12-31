"""OpenID Connect login (authorization code flow with PKCE).

The provider's metadata and keys are read on every login, so key rotations need
no restart; logins are rare enough for that not to matter.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from typing import Any, NamedTuple
from urllib.parse import urlencode, urlsplit

import jwt
import requests

from .config import OidcConfig

SCOPE = "openid profile email"
TIMEOUT = 10.0
CLOCK_SKEW = 30
# Signature algorithms with a public key. HMAC and "none" stay out: they would let
# anyone who knows a public value forge a token.
ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"]


class OidcError(Exception):
    """The provider could not be reached or its answer can't be trusted."""


class Attempt(NamedTuple):
    """Secrets of one login, kept in the browser between the redirect and the callback."""

    state: str
    nonce: str
    verifier: str

    @classmethod
    def new(cls) -> Attempt:
        return cls(*(secrets.token_urlsafe(32) for _ in range(3)))

    def dump(self) -> str:
        return ".".join(self)

    @classmethod
    def load(cls, value: str) -> Attempt | None:
        parts = value.split(".")
        return cls(*parts) if len(parts) == 3 and all(parts) else None


class Identity(NamedTuple):
    issuer: str
    subject: str
    name: str | None
    email: str | None
    picture: str | None


def _json(method: str, url: str, **kwargs: Any) -> dict[str, Any]:
    try:
        response = requests.request(method, url, timeout=TIMEOUT, **kwargs)
        response.raise_for_status()
        body = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise OidcError(f"{method} {url}: {exc}") from exc
    if not isinstance(body, dict):
        raise OidcError(f"{method} {url}: expected a JSON object")
    return body


def _metadata(config: OidcConfig) -> dict[str, Any]:
    metadata = _json("GET", f"{config.issuer}/.well-known/openid-configuration")
    if str(metadata.get("issuer", "")).rstrip("/") != config.issuer:
        raise OidcError(f"the provider calls itself {metadata.get('issuer')!r}, not {config.issuer!r}")
    for key in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        if not isinstance(metadata.get(key), str):
            raise OidcError(f"the provider's metadata has no {key}")
    return metadata


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorization_url(config: OidcConfig, attempt: Attempt) -> str:
    """Where to send the browser to log in. Raises ``OidcError``."""
    params = {
        "response_type": "code",
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "scope": SCOPE,
        "state": attempt.state,
        "nonce": attempt.nonce,
        "code_challenge": _challenge(attempt.verifier),
        "code_challenge_method": "S256",
    }
    endpoint = _metadata(config)["authorization_endpoint"]
    return f"{endpoint}{'&' if '?' in endpoint else '?'}{urlencode(params)}"


def authenticate(config: OidcConfig, attempt: Attempt, code: str) -> Identity:
    """Exchanges the callback's code for a verified identity. Raises ``OidcError``."""
    metadata = _metadata(config)
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": config.redirect_uri,
        "client_id": config.client_id,
        "code_verifier": attempt.verifier,
    }
    if config.client_secret:
        form["client_secret"] = config.client_secret
    id_token = _json("POST", metadata["token_endpoint"], data=form).get("id_token")
    if not isinstance(id_token, str):
        raise OidcError("the token response has no id_token")

    claims = _verify(id_token, _json("GET", metadata["jwks_uri"]), metadata["issuer"], config.client_id)
    if not hmac.compare_digest(str(claims.get("nonce", "")).encode(), attempt.nonce.encode()):
        raise OidcError("the ID token belongs to another login")
    return Identity(
        issuer=config.issuer,
        subject=claims["sub"],
        name=_text(claims.get("name")) or _text(claims.get("preferred_username")),
        email=_text(claims.get("email")),
        picture=_web_address(claims.get("picture")),
    )


def _verify(id_token: str, jwks: dict[str, Any], issuer: str, client_id: str) -> dict[str, Any]:
    try:
        kid = jwt.get_unverified_header(id_token).get("kid")
        keys = [k for k in jwt.PyJWKSet.from_dict(jwks).keys if kid is None or k.key_id == kid]
        if not keys:
            raise OidcError(f"the provider publishes no key {kid!r}")
        claims: dict[str, Any] = jwt.decode(
            id_token,
            keys[0],
            algorithms=ALGORITHMS,
            audience=client_id,
            issuer=issuer,
            leeway=CLOCK_SKEW,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise OidcError(f"invalid ID token: {exc}") from exc
    if claims.get("azp", client_id) != client_id or not claims["sub"]:
        raise OidcError("the ID token was issued to another client or has no subject")
    return claims


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _web_address(value: Any) -> str | None:
    url = _text(value)
    try:
        return url if url and urlsplit(url).scheme in ("http", "https") else None
    except ValueError:
        return None
