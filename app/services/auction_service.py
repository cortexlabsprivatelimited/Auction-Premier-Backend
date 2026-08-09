import asyncpg

from app.errors import insufficient_points, no_player_on_block, no_players_available, not_found, validation_error
from app.schemas.auction import (
    AuctionLogEntry,
    AuctionMode,
    AuctionState,
    MarkUnsoldResponse,
    PlayerOnBlockResponse,
    SellResponse,
    SetModeResponse,
    UndoLastResponse,
)
from app.services import bidding_service, players_service, teams_service

_TEAM_COLUMNS = "id, name, total_points, spent_points, created_at"
_LOG_COLUMNS = "id, player_id, player_name, team_id, team_name, price, action, created_at"


def _log_to_schema(row: asyncpg.Record) -> AuctionLogEntry:
    return AuctionLogEntry(
        id=str(row["id"]),
        player_id=str(row["player_id"]),
        player_name=row["player_name"],
        team_id=str(row["team_id"]) if row["team_id"] else None,
        team_name=row["team_name"],
        price=row["price"],
        action=row["action"],
        created_at=row["created_at"].isoformat(),
    )


async def _upsert_auction_state(conn: asyncpg.Connection, user_id: str, player_id: str | None, mode: str) -> None:
    await conn.execute(
        """
        INSERT INTO auction_state (user_id, current_player_id, mode, updated_at)
        VALUES ($1, $2, $3, now())
        ON CONFLICT (user_id) DO UPDATE SET
            current_player_id = EXCLUDED.current_player_id,
            mode = EXCLUDED.mode,
            updated_at = now()
        """,
        user_id,
        player_id,
        mode,
    )


async def _clear_current_player(conn: asyncpg.Connection, user_id: str) -> None:
    await conn.execute("UPDATE auction_state SET current_player_id = NULL WHERE user_id = $1", user_id)


async def _reset_bidding_session(conn: asyncpg.Connection, user_id: str, player_id: str, starting_bid: int) -> None:
    await conn.execute(
        """
        INSERT INTO bidding_session (user_id, player_id, round_id, starting_bid, current_bid, current_bidder_team_id)
        VALUES ($1, $2, gen_random_uuid(), $3, 0, NULL)
        ON CONFLICT (user_id) DO UPDATE SET
            player_id = EXCLUDED.player_id,
            round_id = EXCLUDED.round_id,
            starting_bid = EXCLUDED.starting_bid,
            current_bid = 0,
            current_bidder_team_id = NULL
        """,
        user_id,
        player_id,
        starting_bid,
    )


async def _clear_bidding_session(conn: asyncpg.Connection, user_id: str) -> None:
    # round_id is NOT NULL in the schema; a fresh throwaway uuid is fine since
    # "no active round" is determined by player_id IS NULL, not round_id.
    await conn.execute(
        """
        INSERT INTO bidding_session (user_id, player_id, round_id, starting_bid, current_bid, current_bidder_team_id)
        VALUES ($1, NULL, gen_random_uuid(), 0, 0, NULL)
        ON CONFLICT (user_id) DO UPDATE SET
            player_id = NULL, round_id = gen_random_uuid(), starting_bid = 0, current_bid = 0, current_bidder_team_id = NULL
        """,
        user_id,
    )


async def get_auction_state(conn: asyncpg.Connection, user_id: str) -> AuctionState:
    row = await conn.fetchrow("SELECT current_player_id, mode FROM auction_state WHERE user_id = $1", user_id)
    if row is None:
        return AuctionState(current_player_id=None, mode="bidding")
    return AuctionState(
        current_player_id=str(row["current_player_id"]) if row["current_player_id"] else None,
        mode=row["mode"],
    )


async def pick_next(conn: asyncpg.Connection, user_id: str) -> PlayerOnBlockResponse:
    async with conn.transaction():
        player_row = await conn.fetchrow(
            f"""
            SELECT {players_service.PLAYER_COLUMNS} FROM players
            WHERE user_id = $1 AND status = 'available' AND category = 'auction'
            ORDER BY random() LIMIT 1
            FOR UPDATE
            """,
            user_id,
        )
        if player_row is None:
            raise no_players_available()

        await _upsert_auction_state(conn, user_id, player_row["id"], "bidding")
        await _reset_bidding_session(conn, user_id, player_row["id"], player_row["base_price"])

        auction_state = AuctionState(current_player_id=str(player_row["id"]), mode="bidding")
        bidding_session = await bidding_service.get_session(conn, user_id)

    return PlayerOnBlockResponse(
        player=players_service.row_to_player(player_row),
        auction_state=auction_state,
        bidding_session=bidding_session,
    )


async def present(conn: asyncpg.Connection, user_id: str, player_id: str) -> PlayerOnBlockResponse:
    async with conn.transaction():
        player_row = await conn.fetchrow(
            f"SELECT {players_service.PLAYER_COLUMNS} FROM players WHERE id = $1 AND user_id = $2 FOR UPDATE",
            player_id,
            user_id,
        )
        if player_row is None:
            raise not_found("Player not found.")

        mode: AuctionMode = "owner" if player_row["category"] in ("owner", "icon", "nonPlayingOwner") else "bidding"
        await _upsert_auction_state(conn, user_id, player_row["id"], mode)

        if mode == "bidding":
            await _reset_bidding_session(conn, user_id, player_row["id"], player_row["base_price"])
        else:
            await _clear_bidding_session(conn, user_id)

        auction_state = AuctionState(current_player_id=str(player_row["id"]), mode=mode)
        bidding_session = await bidding_service.get_session(conn, user_id)

    return PlayerOnBlockResponse(
        player=players_service.row_to_player(player_row),
        auction_state=auction_state,
        bidding_session=bidding_session,
    )


async def set_mode(conn: asyncpg.Connection, user_id: str, mode: AuctionMode) -> SetModeResponse:
    async with conn.transaction():
        state_row = await conn.fetchrow(
            "SELECT current_player_id FROM auction_state WHERE user_id = $1 FOR UPDATE", user_id
        )
        if state_row is None or state_row["current_player_id"] is None:
            raise no_player_on_block()
        current_player_id = state_row["current_player_id"]

        await conn.execute("UPDATE auction_state SET mode = $1 WHERE user_id = $2", mode, user_id)

        if mode == "bidding":
            base_price = await conn.fetchval(
                "SELECT base_price FROM players WHERE id = $1 AND user_id = $2",
                current_player_id,
                user_id,
            )
            await _reset_bidding_session(conn, user_id, current_player_id, base_price or 0)
        else:
            await _clear_bidding_session(conn, user_id)

        auction_state = AuctionState(current_player_id=str(current_player_id), mode=mode)
        bidding_session = await bidding_service.get_session(conn, user_id)

    return SetModeResponse(auction_state=auction_state, bidding_session=bidding_session)


async def _finalize(conn: asyncpg.Connection, user_id: str, team_id: str, price: int, action: str) -> SellResponse:
    async with conn.transaction():
        state_row = await conn.fetchrow(
            "SELECT current_player_id FROM auction_state WHERE user_id = $1 FOR UPDATE", user_id
        )
        if state_row is None or state_row["current_player_id"] is None:
            raise no_player_on_block()
        player_id = state_row["current_player_id"]

        team_row = await conn.fetchrow(
            "SELECT id, name, total_points, spent_points FROM teams WHERE id = $1 AND user_id = $2 FOR UPDATE",
            team_id,
            user_id,
        )
        if team_row is None:
            raise not_found("Team not found.")

        player_category = await conn.fetchval(
            "SELECT category FROM players WHERE id = $1 AND user_id = $2", player_id, user_id
        )
        # Non-playing owners don't occupy a squad slot -- exempt from the cap.
        if player_category != "nonPlayingOwner":
            max_players = await conn.fetchval(
                "SELECT max_players_per_team FROM club_config WHERE user_id = $1", user_id
            )
            if max_players is not None:
                squad_size = await conn.fetchval(
                    "SELECT count(*) FROM players WHERE team_id = $1 AND user_id = $2 "
                    "AND status = 'sold' AND category != 'nonPlayingOwner'",
                    team_id,
                    user_id,
                )
                if squad_size >= max_players:
                    raise validation_error(f"{team_row['name']} already has the maximum of {max_players} players.")

        if price > 0:
            remaining = team_row["total_points"] - team_row["spent_points"]
            if price > remaining:
                raise insufficient_points(f"{team_row['name']} only has {remaining} points left.")

        player_row = await conn.fetchrow(
            f"""
            UPDATE players SET status = 'sold', team_id = $1, sold_price = $2
            WHERE id = $3 AND user_id = $4
            RETURNING {players_service.PLAYER_COLUMNS}
            """,
            team_id,
            price,
            player_id,
            user_id,
        )

        team_row = await conn.fetchrow(
            f"""
            UPDATE teams SET spent_points = spent_points + $1
            WHERE id = $2 AND user_id = $3
            RETURNING {_TEAM_COLUMNS}
            """,
            price,
            team_id,
            user_id,
        )

        log_row = await conn.fetchrow(
            f"""
            INSERT INTO auction_log (user_id, player_id, player_name, team_id, team_name, price, action)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING {_LOG_COLUMNS}
            """,
            user_id,
            player_id,
            player_row["name"],
            team_id,
            team_row["name"],
            price,
            action,
        )

        await _clear_current_player(conn, user_id)
        await _clear_bidding_session(conn, user_id)

    return SellResponse(
        player=players_service.row_to_player(player_row),
        team=teams_service.row_to_team(team_row),
        log_entry=_log_to_schema(log_row),
    )


async def sell(conn: asyncpg.Connection, user_id: str, team_id: str, price: int) -> SellResponse:
    if price <= 0:
        raise validation_error("Enter a bid amount greater than zero.")
    return await _finalize(conn, user_id, team_id, price, "sold")


async def assign_owner(conn: asyncpg.Connection, user_id: str, team_id: str, price: int) -> SellResponse:
    if price < 0:
        raise validation_error("Price cannot be negative.")
    return await _finalize(conn, user_id, team_id, price, "owner")


async def mark_unsold(conn: asyncpg.Connection, user_id: str) -> MarkUnsoldResponse:
    async with conn.transaction():
        state_row = await conn.fetchrow(
            "SELECT current_player_id FROM auction_state WHERE user_id = $1 FOR UPDATE", user_id
        )
        if state_row is None or state_row["current_player_id"] is None:
            raise no_player_on_block()
        player_id = state_row["current_player_id"]

        player_row = await conn.fetchrow(
            f"""
            UPDATE players SET status = 'unsold', team_id = NULL, sold_price = NULL
            WHERE id = $1 AND user_id = $2
            RETURNING {players_service.PLAYER_COLUMNS}
            """,
            player_id,
            user_id,
        )

        log_row = await conn.fetchrow(
            f"""
            INSERT INTO auction_log (user_id, player_id, player_name, team_id, team_name, price, action)
            VALUES ($1, $2, $3, NULL, NULL, NULL, 'unsold')
            RETURNING {_LOG_COLUMNS}
            """,
            user_id,
            player_id,
            player_row["name"],
        )

        await _clear_current_player(conn, user_id)
        await _clear_bidding_session(conn, user_id)

    return MarkUnsoldResponse(player=players_service.row_to_player(player_row), log_entry=_log_to_schema(log_row))


async def undo_last(conn: asyncpg.Connection, user_id: str) -> UndoLastResponse:
    # An accidental bid on the player currently on the block takes priority
    # over reversing a past completed sale -- that's almost always what the
    # auctioneer means by "undo" while a round is still open.
    bid_undo = await bidding_service.undo_last_bid(conn, user_id)
    if bid_undo is not None:
        reversed_bid, session = bid_undo
        return UndoLastResponse(reversed_bid=reversed_bid, bidding_session=session)

    async with conn.transaction():
        log_row = await conn.fetchrow(
            f"""
            SELECT {_LOG_COLUMNS} FROM auction_log
            WHERE user_id = $1 ORDER BY created_at DESC LIMIT 1
            FOR UPDATE
            """,
            user_id,
        )
        if log_row is None:
            return UndoLastResponse(reversed_entry=None, player=None)

        if log_row["action"] in ("sold", "owner") and log_row["team_id"] is not None:
            await conn.execute(
                "UPDATE teams SET spent_points = spent_points - $1 WHERE id = $2 AND user_id = $3",
                log_row["price"] or 0,
                log_row["team_id"],
                user_id,
            )

        player_row = await conn.fetchrow(
            f"""
            UPDATE players SET status = 'available', team_id = NULL, sold_price = NULL
            WHERE id = $1 AND user_id = $2
            RETURNING {players_service.PLAYER_COLUMNS}
            """,
            log_row["player_id"],
            user_id,
        )

        await conn.execute("DELETE FROM auction_log WHERE id = $1 AND user_id = $2", log_row["id"], user_id)

    return UndoLastResponse(
        reversed_entry=_log_to_schema(log_row),
        player=players_service.row_to_player(player_row),
    )


async def get_log(conn: asyncpg.Connection, user_id: str, limit: int) -> list[AuctionLogEntry]:
    rows = await conn.fetch(
        f"""
        SELECT {_LOG_COLUMNS} FROM auction_log
        WHERE user_id = $1 ORDER BY created_at DESC LIMIT $2
        """,
        user_id,
        limit,
    )
    return [_log_to_schema(r) for r in rows]
