import asyncpg

from app.errors import already_leading, insufficient_points, no_player_on_block, not_found
from app.schemas.bidding import BidLogEntry, BiddingSession, empty_bidding_session

DEFAULT_INCREMENT = 100


async def get_increment(conn: asyncpg.Connection, user_id: str, current_bid: int) -> int:
    row = await conn.fetchrow(
        "SELECT increment FROM bid_increment_rules WHERE user_id = $1 AND threshold <= $2 "
        "ORDER BY threshold DESC LIMIT 1",
        user_id,
        current_bid,
    )
    return row["increment"] if row is not None else DEFAULT_INCREMENT


def compute_bid_amount(starting_bid: int, current_bid: int, step: int) -> int:
    if current_bid > 0:
        return current_bid + step
    return max(starting_bid, step)


async def fetch_bid_log(conn: asyncpg.Connection, user_id: str, round_id: str | None) -> list[BidLogEntry]:
    if round_id is None:
        return []
    rows = await conn.fetch(
        """
        SELECT bl.id, bl.team_id, t.name AS team_name, bl.amount, bl.created_at
        FROM bid_log bl
        JOIN teams t ON t.id = bl.team_id
        WHERE bl.user_id = $1 AND bl.round_id = $2
        ORDER BY bl.created_at
        """,
        user_id,
        round_id,
    )
    return [
        BidLogEntry(
            id=str(r["id"]),
            team_id=str(r["team_id"]),
            team_name=r["team_name"],
            amount=r["amount"],
            created_at=r["created_at"].isoformat(),
        )
        for r in rows
    ]


async def get_session(conn: asyncpg.Connection, user_id: str) -> BiddingSession:
    row = await conn.fetchrow(
        "SELECT player_id, round_id, starting_bid, current_bid, current_bidder_team_id "
        "FROM bidding_session WHERE user_id = $1",
        user_id,
    )
    if row is None or row["player_id"] is None:
        return empty_bidding_session()

    step = await get_increment(conn, user_id, row["current_bid"])
    next_amount = compute_bid_amount(row["starting_bid"], row["current_bid"], step)
    bid_log = await fetch_bid_log(conn, user_id, row["round_id"])

    return BiddingSession(
        player_id=str(row["player_id"]),
        round_id=str(row["round_id"]) if row["round_id"] else None,
        starting_bid=row["starting_bid"],
        current_bid=row["current_bid"],
        current_bidder_team_id=str(row["current_bidder_team_id"]) if row["current_bidder_team_id"] else None,
        next_bid_amount=next_amount,
        bid_log=bid_log,
    )


async def undo_last_bid(conn: asyncpg.Connection, user_id: str) -> tuple[BidLogEntry, BiddingSession] | None:
    """Reverses the most recent bid on whoever's currently on the block --
    for an auctioneer catching an accidental click before the round closes.
    Bids never touch teams.spent_points (only a finalized sale does), so
    this only needs to roll back bidding_session + delete the bid_log row.

    Returns None if there's no active round or no bid to undo, so the
    caller (auction_service.undo_last) can fall back to reversing the last
    *completed* round instead.
    """
    async with conn.transaction():
        session_row = await conn.fetchrow(
            "SELECT player_id, round_id FROM bidding_session WHERE user_id = $1 FOR UPDATE",
            user_id,
        )
        if session_row is None or session_row["player_id"] is None:
            return None

        last_bid_row = await conn.fetchrow(
            """
            SELECT bl.id, bl.team_id, t.name AS team_name, bl.amount, bl.created_at
            FROM bid_log bl
            JOIN teams t ON t.id = bl.team_id
            WHERE bl.user_id = $1 AND bl.round_id = $2
            ORDER BY bl.created_at DESC
            LIMIT 1
            FOR UPDATE OF bl
            """,
            user_id,
            session_row["round_id"],
        )
        if last_bid_row is None:
            return None

        await conn.execute("DELETE FROM bid_log WHERE id = $1 AND user_id = $2", last_bid_row["id"], user_id)

        previous_row = await conn.fetchrow(
            """
            SELECT team_id, amount FROM bid_log
            WHERE user_id = $1 AND round_id = $2
            ORDER BY created_at DESC
            LIMIT 1
            """,
            user_id,
            session_row["round_id"],
        )
        new_bid = previous_row["amount"] if previous_row is not None else 0
        new_bidder = previous_row["team_id"] if previous_row is not None else None

        await conn.execute(
            "UPDATE bidding_session SET current_bid = $1, current_bidder_team_id = $2 WHERE user_id = $3",
            new_bid,
            new_bidder,
            user_id,
        )

        reversed_bid = BidLogEntry(
            id=str(last_bid_row["id"]),
            team_id=str(last_bid_row["team_id"]),
            team_name=last_bid_row["team_name"],
            amount=last_bid_row["amount"],
            created_at=last_bid_row["created_at"].isoformat(),
        )

    return reversed_bid, await get_session(conn, user_id)


async def place_bid(conn: asyncpg.Connection, user_id: str, team_id: str) -> BiddingSession:
    async with conn.transaction():
        session_row = await conn.fetchrow(
            "SELECT player_id, round_id, starting_bid, current_bid, current_bidder_team_id "
            "FROM bidding_session WHERE user_id = $1 FOR UPDATE",
            user_id,
        )
        if session_row is None or session_row["player_id"] is None:
            raise no_player_on_block()
        if session_row["current_bidder_team_id"] and str(session_row["current_bidder_team_id"]) == team_id:
            raise already_leading()

        team_row = await conn.fetchrow(
            "SELECT total_points, spent_points FROM teams WHERE id = $1 AND user_id = $2 FOR UPDATE",
            team_id,
            user_id,
        )
        if team_row is None:
            raise not_found("That team could not be found.")

        step = await get_increment(conn, user_id, session_row["current_bid"])
        amount = compute_bid_amount(session_row["starting_bid"], session_row["current_bid"], step)

        remaining = team_row["total_points"] - team_row["spent_points"]
        if amount > remaining:
            raise insufficient_points(f"That team only has {remaining} points left.")

        await conn.execute(
            "UPDATE bidding_session SET current_bid = $1, current_bidder_team_id = $2 WHERE user_id = $3",
            amount,
            team_id,
            user_id,
        )
        await conn.execute(
            "INSERT INTO bid_log (user_id, player_id, round_id, team_id, amount) VALUES ($1, $2, $3, $4, $5)",
            user_id,
            session_row["player_id"],
            session_row["round_id"],
            team_id,
            amount,
        )

    return await get_session(conn, user_id)
