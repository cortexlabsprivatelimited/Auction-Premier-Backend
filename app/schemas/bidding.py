from app.schemas.common import CamelModel


class BidLogEntry(CamelModel):
    id: str
    team_id: str
    team_name: str
    amount: int
    created_at: str


class BiddingSession(CamelModel):
    player_id: str | None
    round_id: str | None
    starting_bid: int
    current_bid: int
    current_bidder_team_id: str | None
    next_bid_amount: int
    bid_log: list[BidLogEntry]


class PlaceBidRequest(CamelModel):
    team_id: str


def empty_bidding_session() -> BiddingSession:
    return BiddingSession(
        player_id=None,
        round_id=None,
        starting_bid=0,
        current_bid=0,
        current_bidder_team_id=None,
        next_bid_amount=0,
        bid_log=[],
    )
