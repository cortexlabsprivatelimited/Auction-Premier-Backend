import asyncpg
from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from supabase import Client

from app.dependencies import get_current_user, get_db, get_supabase_admin, require_owner
from app.schemas.players import (
    PhotoUploadResponse,
    Player,
    PlayerBulkCreate,
    PlayerCategory,
    PlayerCreate,
    PlayerStatus,
    PlayerUpdate,
)
from app.security import AuthenticatedUser
from app.services import players_service, storage_service

router = APIRouter(prefix="/players", tags=["players"])


@router.get("", response_model=list[Player])
async def list_players(
    status_filter: PlayerStatus | None = Query(default=None, alias="status"),
    category_filter: PlayerCategory | None = Query(default=None, alias="category"),
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> list[Player]:
    return await players_service.list_players(conn, user.id, status_filter, category_filter)


@router.post("", response_model=Player, status_code=status.HTTP_201_CREATED)
async def create_player(
    body: PlayerCreate,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Player:
    return await players_service.create_player(conn, user.id, body)


@router.post("/bulk", response_model=list[Player], status_code=status.HTTP_201_CREATED)
async def create_players_bulk(
    body: PlayerBulkCreate,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> list[Player]:
    return await players_service.create_players_bulk(conn, user.id, body.players)


@router.post("/{player_id}/photo", response_model=PhotoUploadResponse)
async def upload_player_photo(
    player_id: str,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(require_owner),
    supabase_admin: Client = Depends(get_supabase_admin),
) -> PhotoUploadResponse:
    url = await storage_service.upload_image(supabase_admin, "player-photos", user.id, file)
    return PhotoUploadResponse(photo_url=url)


@router.patch("/{player_id}", response_model=Player)
async def update_player(
    player_id: str,
    body: PlayerUpdate,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Player:
    return await players_service.update_player(conn, user.id, player_id, body)


@router.delete("/{player_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_player(
    player_id: str,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Response:
    await players_service.delete_player(conn, user.id, player_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{player_id}/reset-to-pool", response_model=Player)
async def reset_to_pool(
    player_id: str,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> Player:
    return await players_service.reset_to_pool(conn, user.id, player_id)
