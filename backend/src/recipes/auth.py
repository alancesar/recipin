"""Login, logout and the current user."""

from __future__ import annotations

import hmac
import logging

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse

from . import db, oidc, telemetry
from .config import OidcConfig, get_settings
from .deps import SESSION_COOKIE, Conn, CurrentUser
from .schemas import ErrorResponse, Me, MeUpdate
from .types import User

LOGIN_COOKIE = "recipin_login"
LOGIN_COOKIE_PATH = "/api/auth"
LOGIN_MAX_AGE = 10 * 60
# Frontend route (in Portuguese, like the others) that explains a failed login.
FAILED_LOGIN_PATH = "/entrar?erro=login"

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth")


def _oidc_config() -> OidcConfig:
    config = get_settings().oidc
    if config is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            {"code": "login_disabled", "message": "O login não está configurado."},
        )
    return config


@router.get("/login", status_code=status.HTTP_302_FOUND, responses={404: {"model": ErrorResponse}})
def login() -> RedirectResponse:
    """Sends the browser to the identity provider."""
    config = _oidc_config()
    attempt = oidc.Attempt.new()
    try:
        url = oidc.authorization_url(config, attempt)
    except oidc.OidcError as exc:
        return _failed(config, str(exc))
    response = RedirectResponse(url, status.HTTP_302_FOUND)
    response.set_cookie(
        LOGIN_COOKIE,
        attempt.dump(),
        max_age=LOGIN_MAX_AGE,
        path=LOGIN_COOKIE_PATH,
        secure=config.secure_cookies,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/callback", status_code=status.HTTP_302_FOUND, responses={404: {"model": ErrorResponse}})
def callback(
    request: Request,
    conn: Conn,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Where the identity provider sends the browser back: opens the session."""
    config = _oidc_config()
    attempt = oidc.Attempt.load(request.cookies.get(LOGIN_COOKIE, ""))
    if attempt is None or not hmac.compare_digest((state or "").encode(), attempt.state.encode()):
        return _failed(config, "the callback doesn't match a login started in this browser")
    if error or not code:
        return _failed(config, f"the provider answered {error or 'without a code'!r}")
    try:
        identity = oidc.authenticate(config, attempt, code)
    except oidc.OidcError as exc:
        return _failed(config, str(exc))

    user = db.login_user(conn, *identity)
    response = RedirectResponse(f"{config.public_url}/", status.HTTP_302_FOUND)
    response.set_cookie(
        SESSION_COOKIE,
        db.create_session(conn, user["id"]),
        max_age=int(db.SESSION_LIFETIME.total_seconds()),
        secure=config.secure_cookies,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(LOGIN_COOKIE, path=LOGIN_COOKIE_PATH)
    telemetry.record_auth_login(result="success")
    logger.info("User #%d logged in", user["id"], extra={"user_id": user["id"]})
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, conn: Conn) -> None:
    """Ends this browser's session. The one at the identity provider stays open."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.delete_session(conn, token)
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", response_model=Me, responses={401: {"model": ErrorResponse}})
def me(user: CurrentUser) -> Me:
    return _me(user)


@router.put(
    "/me", response_model=Me, responses={401: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}
)
def update_me(body: MeUpdate, user: CurrentUser, conn: Conn) -> Me:
    """Names the local user. With login on, the name comes from the provider."""
    if get_settings().oidc is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"code": "managed_by_provider", "message": "O nome vem da conta usada para entrar."},
        )
    db.rename_user(conn, user["id"], body.name)
    return _me({**user, "name": body.name})


def _me(user: User) -> Me:
    return Me(**user, login_enabled=get_settings().oidc is not None)


def _failed(config: OidcConfig, reason: str) -> RedirectResponse:
    telemetry.record_auth_login(result="failed")
    logger.warning("Login failed: %s", reason, extra={"reason": reason})
    response = RedirectResponse(f"{config.public_url}{FAILED_LOGIN_PATH}", status.HTTP_302_FOUND)
    response.delete_cookie(LOGIN_COOKIE, path=LOGIN_COOKIE_PATH)
    return response
