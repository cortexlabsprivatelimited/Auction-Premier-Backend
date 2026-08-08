import asyncpg

from app.errors import not_found, validation_error
from app.schemas.players import Player, PlayerCategory, PlayerCreate, PlayerStatus, PlayerUpdate

PLAYER_COLUMNS = (
    "id, name, photo_url, base_price, status, category, team_id, owner_team_id, sold_price, created_at"
)


def row_to_player(row: asyncpg.Record) -> Player:
    return Player(
        id=str(row["id"]),
        name=row["name"],
        photo_url=row["photo_url"],
        base_price=row["base_price"],
        status=row["status"],
        category=row["category"],
        team_id=str(row["team_id"]) if row["team_id"] else None,
        owner_team_id=str(row["owner_team_id"]) if row["owner_team_id"] else None,
        sold_price=row["sold_price"],
        created_at=row["created_at"].isoformat(),
    )


async def _validate_owner_team(conn: asyncpg.Connection, user_id: str, owner_team_id: str | None) -> None:
    if owner_team_id is None:
        return
    exists = await conn.fetchval("SELECT 1 FROM teams WHERE id = $1 AND user_id = $2", owner_team_id, user_id)
    if not exists:
        raise validation_error("ownerTeamId does not refer to a team you own.")


async def list_players(
    conn: asyncpg.Connection,
    user_id: str,
    status_filter: PlayerStatus | None,
    category_filter: PlayerCategory | None,
) -> list[Player]:
    conditions = ["user_id = $1"]
    params: list[object] = [user_id]
    if status_filter is not None:
        params.append(status_filter)
        conditions.append(f"status = ${len(params)}")
    if category_filter is not None:
        params.append(category_filter)
        conditions.append(f"category = ${len(params)}")

    rows = await conn.fetch(
        f"SELECT {PLAYER_COLUMNS} FROM players WHERE {' AND '.join(conditions)} ORDER BY created_at",
        *params,
    )
    return [row_to_player(r) for r in rows]


async def create_player(conn: asyncpg.Connection, user_id: str, body: PlayerCreate) -> Player:
    name = body.name.strip()
    if not name:
        raise validation_error("Player name is required.")
    await _validate_owner_team(conn, user_id, body.owner_team_id)

    row = await conn.fetchrow(
        f"""
        INSERT INTO players (user_id, name, photo_url, base_price, category, owner_team_id, status)
        VALUES ($1, $2, $3, $4, $5, $6, 'available')
        RETURNING {PLAYER_COLUMNS}
        """,
        user_id,
        name,
        body.photo_url,
        body.base_price,
        body.category,
        body.owner_team_id,
    )
    return row_to_player(row)


async def create_players_bulk(conn: asyncpg.Connection, user_id: str, players: list[PlayerCreate]) -> list[Player]:
    created: list[Player] = []
    async with conn.transaction():
        for body in players:
            created.append(await create_player(conn, user_id, body))
    return created


async def update_player(conn: asyncpg.Connection, user_id: str, player_id: str, body: PlayerUpdate) -> Player:
    fields: list[str] = []
    values: list[object] = []

    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise validation_error("Player name is required.")
        fields.append("name")
        values.append(name)
    if body.photo_url is not None:
        fields.append("photo_url")
        values.append(body.photo_url)
    if body.base_price is not None:
        fields.append("base_price")
        values.append(body.base_price)
    if body.category is not None:
        fields.append("category")
        values.append(body.category)
    if body.owner_team_id is not None:
        await _validate_owner_team(conn, user_id, body.owner_team_id)
        fields.append("owner_team_id")
        values.append(body.owner_team_id)

    if not fields:
        row = await conn.fetchrow(
            f"SELECT {PLAYER_COLUMNS} FROM players WHERE id = $1 AND user_id = $2", player_id, user_id
        )
        if row is None:
            raise not_found("Player not found.")
        return row_to_player(row)

    set_clause = ", ".join(f"{field} = ${i + 3}" for i, field in enumerate(fields))
    row = await conn.fetchrow(
        f"""
        UPDATE players SET {set_clause}
        WHERE id = $1 AND user_id = $2
        RETURNING {PLAYER_COLUMNS}
        """,
        player_id,
        user_id,
        *values,
    )
    if row is None:
        raise not_found("Player not found.")
    return row_to_player(row)


async def delete_player(conn: asyncpg.Connection, user_id: str, player_id: str) -> None:
    deleted = await conn.fetchval(
        "DELETE FROM players WHERE id = $1 AND user_id = $2 RETURNING id", player_id, user_id
    )
    if deleted is None:
        raise not_found("Player not found.")


async def reset_to_pool(conn: asyncpg.Connection, user_id: str, player_id: str) -> Player:
    async with conn.transaction():
        row = await conn.fetchrow(
            f"SELECT {PLAYER_COLUMNS} FROM players WHERE id = $1 AND user_id = $2 FOR UPDATE",
            player_id,
            user_id,
        )
        if row is None:
            raise not_found("Player not found.")

        if row["status"] == "sold" and row["team_id"] is not None:
            await conn.execute(
                "UPDATE teams SET spent_points = spent_points - $1 WHERE id = $2 AND user_id = $3",
                row["sold_price"] or 0,
                row["team_id"],
                user_id,
            )

        updated = await conn.fetchrow(
            f"""
            UPDATE players SET status = 'available', team_id = NULL, sold_price = NULL
            WHERE id = $1 AND user_id = $2
            RETURNING {PLAYER_COLUMNS}
            """,
            player_id,
            user_id,
        )
    return row_to_player(updated)
