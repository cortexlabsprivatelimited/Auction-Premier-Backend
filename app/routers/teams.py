import asyncpg
from fastapi import APIRouter, Depends, Response, status

from app.dependencies import get_current_user, get_db, require_owner
from app.schemas.teams import Team, TeamCreate, TeamUpdate
from app.security import AuthenticatedUser
from app.services import teams_service

router = APIRouter(prefix="/teams", tags=["teams"])


@router.get("", response_model=list[Team])
async def list_teams(
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> list[Team]:
    return await teams_service.list_teams(conn, user.id)


@router.post("", response_model=Team, status_code=status.HTTP_201_CREATED)
async def create_team(
    body: TeamCreate,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Team:
    return await teams_service.create_team(conn, user.id, body)


@router.patch("/{team_id}", response_model=Team)
async def update_team(
    team_id: str,
    body: TeamUpdate,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Team:
    return await teams_service.update_team(conn, user.id, team_id, body)


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_team(
    team_id: str,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Response:
    await teams_service.delete_team(conn, user.id, team_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
