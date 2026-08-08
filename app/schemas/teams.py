from app.schemas.common import CamelModel


class Team(CamelModel):
    id: str
    name: str
    total_points: int
    spent_points: int
    created_at: str


class TeamCreate(CamelModel):
    name: str
    total_points: int


class TeamUpdate(CamelModel):
    name: str | None = None
    total_points: int | None = None
