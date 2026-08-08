import asyncpg


async def reset_all(conn: asyncpg.Connection, user_id: str) -> None:
    async with conn.transaction():
        await conn.execute("DELETE FROM bid_log WHERE user_id = $1", user_id)
        await conn.execute("DELETE FROM auction_log WHERE user_id = $1", user_id)
        await conn.execute("DELETE FROM players WHERE user_id = $1", user_id)
        await conn.execute("DELETE FROM teams WHERE user_id = $1", user_id)
        await conn.execute(
            """
            INSERT INTO auction_state (user_id, current_player_id, mode)
            VALUES ($1, NULL, 'bidding')
            ON CONFLICT (user_id) DO UPDATE SET current_player_id = NULL, mode = 'bidding'
            """,
            user_id,
        )
        await conn.execute(
            """
            INSERT INTO bidding_session (user_id, player_id, round_id, starting_bid, current_bid, current_bidder_team_id)
            VALUES ($1, NULL, gen_random_uuid(), 0, 0, NULL)
            ON CONFLICT (user_id) DO UPDATE SET
                player_id = NULL, round_id = gen_random_uuid(), starting_bid = 0, current_bid = 0, current_bidder_team_id = NULL
            """,
            user_id,
        )
