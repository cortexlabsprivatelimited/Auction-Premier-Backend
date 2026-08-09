from app.schemas.common import CamelModel


class BidIncrementRule(CamelModel):
    threshold: int
    increment: int


class ClubConfigOut(CamelModel):
    league_name: str
    logo_url: str | None
    default_team_budget: int
    max_players_per_team: int | None  # None = no limit
    configured: bool
    bid_increment_rules: list[BidIncrementRule]
    updated_at: str | None


class ClubConfigUpdate(CamelModel):
    league_name: str
    logo_url: str | None = None
    default_team_budget: int
    max_players_per_team: int | None = None
    bid_increment_rules: list[BidIncrementRule]


class LogoUploadResponse(CamelModel):
    logo_url: str


DEFAULT_BID_INCREMENT_RULES: list[BidIncrementRule] = [
    BidIncrementRule(threshold=0, increment=100),
    BidIncrementRule(threshold=1000, increment=200),
]
