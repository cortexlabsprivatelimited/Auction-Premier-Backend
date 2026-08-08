from app.schemas.auth import UserOut
from app.schemas.common import CamelModel


class PublicLeagueOut(CamelModel):
    league_id: str  # the league owner's profile id -- used as the path param for the next two endpoints
    league_name: str
    logo_url: str | None


class PublicTeamOut(CamelModel):
    id: str
    name: str


class GuestSessionResponse(CamelModel):
    user: UserOut
    token: str
    team_id: str
    team_name: str
    league_name: str
