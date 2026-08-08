from typing import Literal

from app.schemas.common import CamelModel

PlayerStatus = Literal["available", "sold", "unsold"]
PlayerCategory = Literal["auction", "owner"]


class Player(CamelModel):
    id: str
    name: str
    photo_url: str | None
    base_price: int
    status: PlayerStatus
    category: PlayerCategory
    team_id: str | None
    owner_team_id: str | None
    sold_price: int | None
    created_at: str


class PlayerCreate(CamelModel):
    name: str
    photo_url: str | None = None
    base_price: int = 0
    category: PlayerCategory
    owner_team_id: str | None = None


class PlayerBulkCreate(CamelModel):
    players: list[PlayerCreate]


class PlayerUpdate(CamelModel):
    name: str | None = None
    photo_url: str | None = None
    base_price: int | None = None
    category: PlayerCategory | None = None
    owner_team_id: str | None = None


class PhotoUploadResponse(CamelModel):
    photo_url: str
