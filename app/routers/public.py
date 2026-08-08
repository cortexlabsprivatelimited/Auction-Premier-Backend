import asyncpg
from fastapi import APIRouter, Depends

from app.dependencies import get_db
from app.errors import not_found
from app.schemas.auth import UserOut
from app.schemas.public import GuestSessionResponse, PublicLeagueOut, PublicTeamOut
from app.security import issue_token

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/leagues", response_model=list[PublicLeagueOut])
async def list_leagues(conn: asyncpg.Connection = Depends(get_db)) -> list[PublicLeagueOut]:
    rows = await conn.fetch(
        """
        SELECT user_id, league_name, logo_url
        FROM club_config
        WHERE configured = true AND league_name IS NOT NULL AND league_name != ''
        ORDER BY league_name
        """
    )
    return [
        PublicLeagueOut(league_id=str(r["user_id"]), league_name=r["league_name"], logo_url=r["logo_url"])
        for r in rows
    ]


@router.get("/leagues/{league_id}/teams", response_model=list[PublicTeamOut])
async def list_league_teams(league_id: str, conn: asyncpg.Connection = Depends(get_db)) -> list[PublicTeamOut]:
    rows = await conn.fetch("SELECT id, name FROM teams WHERE user_id = $1 ORDER BY name", league_id)
    return [PublicTeamOut(id=str(r["id"]), name=r["name"]) for r in rows]


@router.post("/leagues/{league_id}/teams/{team_id}/join", response_model=GuestSessionResponse)
async def join_as_team(
    league_id: str, team_id: str, conn: asyncpg.Connection = Depends(get_db)
) -> GuestSessionResponse:
    league = await conn.fetchrow(
        "SELECT league_name FROM club_config WHERE user_id = $1 AND configured = true", league_id
    )
    if league is None:
        raise not_found("League not found.")

    team = await conn.fetchrow("SELECT id, name FROM teams WHERE id = $1 AND user_id = $2", team_id, league_id)
    if team is None:
        raise not_found("Team not found in this league.")

    team_name = team["name"]
    token = issue_token(league_id, email="", role="guest", guest_team_id=team_id, guest_team_name=team_name)

    return GuestSessionResponse(
        user=UserOut(id=league_id, name=team_name, email=""),
        token=token,
        team_id=team_id,
        team_name=team_name,
        league_name=league["league_name"],
    )
