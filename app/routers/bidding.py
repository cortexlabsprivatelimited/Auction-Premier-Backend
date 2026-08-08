import asyncpg
from fastapi import APIRouter, Depends

from app.dependencies import get_current_user, get_db
from app.errors import forbidden
from app.schemas.bidding import BiddingSession, PlaceBidRequest
from app.security import AuthenticatedUser
from app.services import bidding_service

router = APIRouter(prefix="/bidding", tags=["bidding"])


@router.get("/session", response_model=BiddingSession)
async def get_session(
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> BiddingSession:
    return await bidding_service.get_session(conn, user.id)


@router.post("/place", response_model=BiddingSession)
async def place_bid(
    body: PlaceBidRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    conn: asyncpg.Connection = Depends(get_db),
) -> BiddingSession:
    # Guests (joined via /public/... as a specific team) may only ever bid
    # as that team -- the owner can bid on behalf of any team (e.g. if
    # they're running the whole auction solo).
    if user.role == "guest" and body.team_id != user.guest_team_id:
        raise forbidden("You can only bid for your own team.")
    return await bidding_service.place_bid(conn, user.id, body.team_id)
