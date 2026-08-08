from typing import Literal

from app.schemas.bidding import BiddingSession, BidLogEntry
from app.schemas.common import CamelModel
from app.schemas.players import Player
from app.schemas.teams import Team

AuctionMode = Literal["bidding", "owner"]
LogAction = Literal["sold", "unsold", "owner"]


class AuctionState(CamelModel):
    current_player_id: str | None
    mode: AuctionMode


class AuctionLogEntry(CamelModel):
    id: str
    player_id: str
    player_name: str
    team_id: str | None
    team_name: str | None
    price: int | None
    action: LogAction
    created_at: str


class PlayerOnBlockResponse(CamelModel):
    player: Player
    auction_state: AuctionState
    bidding_session: BiddingSession


class SetModeRequest(CamelModel):
    mode: AuctionMode


class SetModeResponse(CamelModel):
    auction_state: AuctionState
    bidding_session: BiddingSession


class SellRequest(CamelModel):
    team_id: str
    price: int


class AssignOwnerRequest(CamelModel):
    team_id: str
    price: int = 0


class SellResponse(CamelModel):
    player: Player
    team: Team
    log_entry: AuctionLogEntry


class MarkUnsoldResponse(CamelModel):
    player: Player
    log_entry: AuctionLogEntry


class UndoLastResponse(CamelModel):
    # A completed sale/unsold/owner-assignment being reversed:
    reversed_entry: AuctionLogEntry | None = None
    player: Player | None = None
    # An in-progress bid being reversed instead (player stays on the block,
    # current_bid/current_bidder_team_id roll back to the previous bid):
    reversed_bid: BidLogEntry | None = None
    bidding_session: BiddingSession | None = None
