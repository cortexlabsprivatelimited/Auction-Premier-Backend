from typing import Literal

from app.schemas.common import CamelModel

PlayerStatus = Literal["available", "sold", "unsold"]
# 'owner', 'icon' and 'nonPlayingOwner' are all pre-tagged-to-a-team,
# manually-presented, never-in-the-random-pool categories -- distinct so a
# team can have any combination of them. 'nonPlayingOwner' is excluded from
# every player-count/squad-size calculation (see club_config's
# max_players_per_team) since they're not actually part of the playing squad.
PlayerCategory = Literal["auction", "owner", "icon", "nonPlayingOwner"]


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
