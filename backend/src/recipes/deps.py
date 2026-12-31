"""FastAPI dependencies shared by the routers."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from . import db
from .config import get_settings
from .engine import Connection
from .types import User

SESSION_COOKIE = "recipin_session"

Conn = Annotated[Connection, Depends(db.get_connection)]


def current_user(request: Request, conn: Conn) -> User:
    """Whoever is logged in; without OIDC settings, the local user owns everything."""
    if get_settings().oidc is None:
        return db.local_user(conn)
    token = request.cookies.get(SESSION_COOKIE)
    user = db.session_user(conn, token) if token else None
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            {"code": "unauthenticated", "message": "Entre para continuar."},
        )
    return user


CurrentUser = Annotated[User, Depends(current_user)]
