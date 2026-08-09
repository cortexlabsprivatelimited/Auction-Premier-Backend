import asyncpg

from app.errors import validation_error
from app.schemas.club_config import (
    DEFAULT_BID_INCREMENT_RULES,
    BidIncrementRule,
    ClubConfigOut,
    ClubConfigUpdate,
)


async def get_club_config(conn: asyncpg.Connection, user_id: str) -> ClubConfigOut:
    row = await conn.fetchrow(
        "SELECT league_name, logo_url, default_team_budget, max_players_per_team, configured, updated_at "
        "FROM club_config WHERE user_id = $1",
        user_id,
    )
    if row is None:
        return ClubConfigOut(
            league_name="",
            logo_url=None,
            default_team_budget=1000,
            max_players_per_team=None,
            configured=False,
            bid_increment_rules=DEFAULT_BID_INCREMENT_RULES,
            updated_at=None,
        )

    rules = await _fetch_rules(conn, user_id)
    return _to_schema(row, rules)


async def save_club_config(conn: asyncpg.Connection, user_id: str, body: ClubConfigUpdate) -> ClubConfigOut:
    if body.default_team_budget < 1:
        raise validation_error("Default team budget must be at least 1.")
    if body.max_players_per_team is not None and body.max_players_per_team < 1:
        raise validation_error("Maximum players per team must be at least 1.")
    if any(rule.increment < 1 for rule in body.bid_increment_rules):
        raise validation_error("Each bid increment rule must have an increment of at least 1.")
    thresholds = [rule.threshold for rule in body.bid_increment_rules]
    if len(thresholds) != len(set(thresholds)):
        raise validation_error("Bid increment rule thresholds must be unique.")

    async with conn.transaction():
        row = await conn.fetchrow(
            """
            INSERT INTO club_config (user_id, league_name, logo_url, default_team_budget, max_players_per_team, configured, updated_at)
            VALUES ($1, $2, $3, $4, $5, true, now())
            ON CONFLICT (user_id) DO UPDATE SET
                league_name = EXCLUDED.league_name,
                logo_url = EXCLUDED.logo_url,
                default_team_budget = EXCLUDED.default_team_budget,
                max_players_per_team = EXCLUDED.max_players_per_team,
                configured = true,
                updated_at = now()
            RETURNING league_name, logo_url, default_team_budget, max_players_per_team, configured, updated_at
            """,
            user_id,
            body.league_name,
            body.logo_url,
            body.default_team_budget,
            body.max_players_per_team,
        )
        await conn.execute("DELETE FROM bid_increment_rules WHERE user_id = $1", user_id)
        if body.bid_increment_rules:
            await conn.executemany(
                "INSERT INTO bid_increment_rules (user_id, threshold, increment) VALUES ($1, $2, $3)",
                [(user_id, rule.threshold, rule.increment) for rule in body.bid_increment_rules],
            )

    return _to_schema(row, body.bid_increment_rules)


async def _fetch_rules(conn: asyncpg.Connection, user_id: str) -> list[BidIncrementRule]:
    rows = await conn.fetch(
        "SELECT threshold, increment FROM bid_increment_rules WHERE user_id = $1 ORDER BY threshold",
        user_id,
    )
    return [BidIncrementRule(threshold=r["threshold"], increment=r["increment"]) for r in rows]


def _to_schema(row: asyncpg.Record, rules: list[BidIncrementRule]) -> ClubConfigOut:
    return ClubConfigOut(
        league_name=row["league_name"],
        logo_url=row["logo_url"],
        default_team_budget=row["default_team_budget"],
        max_players_per_team=row["max_players_per_team"],
        configured=row["configured"],
        bid_increment_rules=rules,
        updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
    )
