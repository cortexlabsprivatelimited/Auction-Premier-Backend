from collections.abc import AsyncIterator

import asyncpg
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, create_client

from app.config import get_settings
from app.db.pool import get_pool
from app.errors import AppError
from app.security import AuthenticatedUser, decode_token

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthenticatedUser:
    if credentials is None:
        raise AppError("UNAUTHORIZED", "Missing bearer token.", 401)
    try:
        return decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise AppError("UNAUTHORIZED", "Invalid or expired token.", 401) from exc


async def require_owner(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    """Gate for organizer-only actions (managing teams/players/club config,
    running the auction, resetting data). Guests who joined via /public/...
    hold a valid token scoped to the same league but must never reach these."""
    if user.role != "owner":
        raise AppError("FORBIDDEN", "This action is only available to the auction organizer.", 403)
    return user


async def get_db() -> AsyncIterator[asyncpg.Connection]:
    pool = get_pool()
    async with pool.acquire() as conn:
        yield conn


def get_supabase_admin() -> Client:
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_secret_key)
