import asyncio
import logging

from pydantic.alias_generators import to_camel
from realtime import AsyncRealtimeClient
from realtime.types import RealtimeSubscribeStates

from app.config import get_settings
from app.db.pool import get_pool
from app.realtime.manager import manager

logger = logging.getLogger(__name__)

_WATCHED_TABLES = ("teams", "players", "auction_state", "bidding_session", "bid_log", "auction_log")

_clients: dict[str, AsyncRealtimeClient] = {}
_refcounts: dict[str, int] = {}
_lock = asyncio.Lock()


def _camel_record(record: dict | None) -> dict | None:
    if record is None:
        return None
    return {to_camel(key): value for key, value in record.items()}


async def _handle_change(user_id: str, table: str, payload: dict) -> None:
    data = payload["data"]
    event = data["type"]

    if table == "bidding_session":
        from app.services import bidding_service

        pool = get_pool()
        async with pool.acquire() as conn:
            session = await bidding_service.get_session(conn, user_id)
        record = session.model_dump(by_alias=True)
    else:
        record = _camel_record(data.get("record"))

    await manager.broadcast(user_id, {"table": table, "event": event, "record": record})


async def start_for_user(user_id: str) -> None:
    """Idempotent per-user subscribe, ref-counted across that user's open sockets."""
    async with _lock:
        _refcounts[user_id] = _refcounts.get(user_id, 0) + 1
        if user_id in _clients:
            return
        settings = get_settings()
        client = AsyncRealtimeClient(
            f"{settings.supabase_url}/realtime/v1",
            token=settings.supabase_secret_key,
        )
        _clients[user_id] = client

    try:
        await client.connect()
        logger.info("Realtime socket connected for user %s", user_id)
        channel = client.channel(f"user-{user_id}-changes")
        for table in _WATCHED_TABLES:
            channel.on_postgres_changes(
                "*",
                table=table,
                schema="public",
                filter=f"user_id=eq.{user_id}",
                callback=lambda payload, table=table: asyncio.ensure_future(
                    _handle_change(user_id, table, payload)
                ),
            )

        def _on_subscribe(status: RealtimeSubscribeStates, err: Exception | None) -> None:
            if status == RealtimeSubscribeStates.SUBSCRIBED:
                logger.info("Realtime channel SUBSCRIBED for user %s", user_id)
            else:
                logger.error("Realtime channel %s for user %s: %s", status, user_id, err)

        await channel.subscribe(_on_subscribe)
    except Exception:
        logger.exception("Failed to start realtime subscription for user %s", user_id)
        async with _lock:
            _clients.pop(user_id, None)


async def stop_for_user(user_id: str) -> None:
    async with _lock:
        if user_id not in _refcounts:
            return
        _refcounts[user_id] -= 1
        if _refcounts[user_id] > 0:
            return
        _refcounts.pop(user_id, None)
        client = _clients.pop(user_id, None)

    if client is not None:
        await client.close()
