import asyncpg

from app.errors import conflict, not_found, validation_error
from app.schemas.teams import Team, TeamCreate, TeamUpdate


def row_to_team(row: asyncpg.Record) -> Team:
    return Team(
        id=str(row["id"]),
        name=row["name"],
        total_points=row["total_points"],
        spent_points=row["spent_points"],
        created_at=row["created_at"].isoformat(),
    )


async def list_teams(conn: asyncpg.Connection, user_id: str) -> list[Team]:
    rows = await conn.fetch(
        "SELECT id, name, total_points, spent_points, created_at "
        "FROM teams WHERE user_id = $1 ORDER BY created_at",
        user_id,
    )
    return [row_to_team(r) for r in rows]


async def create_team(conn: asyncpg.Connection, user_id: str, body: TeamCreate) -> Team:
    name = body.name.strip()
    if not name:
        raise validation_error("Team name is required.")
    if body.total_points < 1:
        raise validation_error("Total points must be at least 1.")

    row = await conn.fetchrow(
        """
        INSERT INTO teams (user_id, name, total_points, spent_points)
        VALUES ($1, $2, $3, 0)
        RETURNING id, name, total_points, spent_points, created_at
        """,
        user_id,
        name,
        body.total_points,
    )
    return row_to_team(row)


async def update_team(conn: asyncpg.Connection, user_id: str, team_id: str, body: TeamUpdate) -> Team:
    fields: list[str] = []
    values: list[object] = []
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise validation_error("Team name is required.")
        fields.append("name")
        values.append(name)
    if body.total_points is not None:
        if body.total_points < 1:
            raise validation_error("Total points must be at least 1.")
        fields.append("total_points")
        values.append(body.total_points)

    if not fields:
        row = await conn.fetchrow(
            "SELECT id, name, total_points, spent_points, created_at "
            "FROM teams WHERE id = $1 AND user_id = $2",
            team_id,
            user_id,
        )
        if row is None:
            raise not_found("Team not found.")
        return row_to_team(row)

    set_clause = ", ".join(f"{field} = ${i + 3}" for i, field in enumerate(fields))
    row = await conn.fetchrow(
        f"""
        UPDATE teams SET {set_clause}
        WHERE id = $1 AND user_id = $2
        RETURNING id, name, total_points, spent_points, created_at
        """,
        team_id,
        user_id,
        *values,
    )
    if row is None:
        raise not_found("Team not found.")
    return row_to_team(row)


async def delete_team(conn: asyncpg.Connection, user_id: str, team_id: str) -> None:
    async with conn.transaction():
        owner_row = await conn.fetchrow(
            "SELECT id, name FROM teams WHERE id = $1 AND user_id = $2", team_id, user_id
        )
        if owner_row is None:
            raise not_found("Team not found.")

        roster_count = await conn.fetchval(
            "SELECT count(*) FROM players WHERE team_id = $1 AND user_id = $2", team_id, user_id
        )
        if roster_count:
            raise conflict(
                "TEAM_HAS_PLAYERS",
                f"{owner_row['name']} still has players on its roster — move them first.",
            )

        await conn.execute("DELETE FROM teams WHERE id = $1 AND user_id = $2", team_id, user_id)
