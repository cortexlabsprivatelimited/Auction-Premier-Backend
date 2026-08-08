import asyncpg
from fastapi import APIRouter, Depends, Query

from app.dependencies import get_current_user, get_db, require_owner
from app.schemas.auction import (
    AssignOwnerRequest,
    AuctionLogEntry,
    AuctionState,
    MarkUnsoldResponse,
    PlayerOnBlockResponse,
    SellRequest,
    SellResponse,
    SetModeRequest,
    SetModeResponse,
    UndoLastResponse,
)
from app.security import AuthenticatedUser
from app.services import auction_service

router = APIRouter(prefix="/auction", tags=["auction"])


@router.get("/state", response_model=AuctionState)
async def get_state(
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> AuctionState:
    return await auction_service.get_auction_state(conn, user.id)


@router.post("/pick-next", response_model=PlayerOnBlockResponse)
async def pick_next(
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> PlayerOnBlockResponse:
    return await auction_service.pick_next(conn, user.id)


@router.post("/present/{player_id}", response_model=PlayerOnBlockResponse)
async def present(
    player_id: str,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> PlayerOnBlockResponse:
    return await auction_service.present(conn, user.id, player_id)


@router.patch("/mode", response_model=SetModeResponse)
async def set_mode(
    body: SetModeRequest,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> SetModeResponse:
    return await auction_service.set_mode(conn, user.id, body.mode)


@router.post("/sell", response_model=SellResponse)
async def sell(
    body: SellRequest,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> SellResponse:
    return await auction_service.sell(conn, user.id, body.team_id, body.price)


@router.post("/assign-owner", response_model=SellResponse)
async def assign_owner(
    body: AssignOwnerRequest,
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> SellResponse:
    return await auction_service.assign_owner(conn, user.id, body.team_id, body.price)


@router.post("/mark-unsold", response_model=MarkUnsoldResponse)
async def mark_unsold(
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> MarkUnsoldResponse:
    return await auction_service.mark_unsold(conn, user.id)


@router.post("/undo-last", response_model=UndoLastResponse)
async def undo_last(
    user: AuthenticatedUser = Depends(require_owner),
    conn: asyncpg.Connection = Depends(get_db),
) -> UndoLastResponse:
    return await auction_service.undo_last(conn, user.id)


@router.get("/log", response_model=list[AuctionLogEntry])
async def get_log(
    limit: int = Query(default=25, ge=1, le=200),
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> list[AuctionLogEntry]:
    return await auction_service.get_log(conn, user.id, limit)
