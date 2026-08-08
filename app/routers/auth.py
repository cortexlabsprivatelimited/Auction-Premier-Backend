import asyncpg
from fastapi import APIRouter, Depends, Response, status

from app.dependencies import get_current_user, get_db
from app.errors import AppError
from app.schemas.auth import AuthResponse, SignInRequest, SignUpRequest, UserOut
from app.security import AuthenticatedUser
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignUpRequest, conn: asyncpg.Connection = Depends(get_db)) -> AuthResponse:
    return await auth_service.sign_up(conn, body.name, body.email, body.password)


@router.post("/signin", response_model=AuthResponse)
async def signin(body: SignInRequest, conn: asyncpg.Connection = Depends(get_db)) -> AuthResponse:
    return await auth_service.sign_in(conn, body.email, body.password)


@router.post("/signout", status_code=status.HTTP_204_NO_CONTENT)
async def signout(_user: AuthenticatedUser = Depends(get_current_user)) -> Response:
    auth_service.sign_out()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
async def me(
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> UserOut:
    row = await conn.fetchrow("SELECT id, name, email FROM profiles WHERE id = $1", user.id)
    if row is None:
        raise AppError("UNAUTHORIZED", "Account no longer exists.", 401)
    return UserOut(id=str(row["id"]), name=row["name"] or "", email=row["email"] or user.email)
