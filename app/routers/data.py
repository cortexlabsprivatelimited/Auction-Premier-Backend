import asyncpg
from fastapi import APIRouter, Depends, Response, status

from app.dependencies import get_db, require_owner
from app.security import AuthenticatedUser
from app.services import data_service

router = APIRouter(prefix="/data", tags=["data"])


@router.delete("/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_all(
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Response:
    await data_service.reset_all(conn, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
