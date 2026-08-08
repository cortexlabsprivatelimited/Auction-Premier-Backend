import uuid

import asyncpg
import bcrypt

from app.errors import AppError
from app.schemas.auth import AuthResponse, UserOut
from app.security import issue_token

MIN_PASSWORD_LENGTH = 6


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


async def sign_up(conn: asyncpg.Connection, name: str, email: str, password: str) -> AuthResponse:
    name = name.strip()
    email = email.strip().lower()
    if not name or not email or len(password) < MIN_PASSWORD_LENGTH:
        raise AppError(
            "VALIDATION_ERROR",
            f"Name, a valid email and a password ({MIN_PASSWORD_LENGTH}+ characters) are required.",
            400,
        )

    existing = await conn.fetchrow("SELECT id FROM profiles WHERE email = $1", email)
    if existing is not None:
        raise AppError("VALIDATION_ERROR", "An account with that email already exists.", 400)

    user_id = str(uuid.uuid4())
    await conn.execute(
        "INSERT INTO profiles (id, name, email, password_hash) VALUES ($1, $2, $3, $4)",
        user_id,
        name,
        email,
        _hash_password(password),
    )

    return AuthResponse(user=UserOut(id=user_id, name=name, email=email), token=issue_token(user_id, email))


async def sign_in(conn: asyncpg.Connection, email: str, password: str) -> AuthResponse:
    email = email.strip().lower()
    row = await conn.fetchrow("SELECT id, name, email, password_hash FROM profiles WHERE email = $1", email)
    if row is None or not _verify_password(password, row["password_hash"]):
        raise AppError("VALIDATION_ERROR", "Invalid email or password.", 401)

    user_id = str(row["id"])
    return AuthResponse(
        user=UserOut(id=user_id, name=row["name"] or "", email=row["email"]),
        token=issue_token(user_id, row["email"]),
    )


def sign_out() -> None:
    # Tokens are stateless (self-signed, not stored server-side), so there's
    # nothing to invalidate here -- kept as a real endpoint for API-contract
    # compatibility; the frontend just discards its local token.
    return None
