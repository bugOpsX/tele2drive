import asyncio
import logging

import redis.asyncio as aioredis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.services.auth import get_active_session_by_token
from app.services.events import job_events_channel

logger = logging.getLogger(__name__)
router = APIRouter(tags=["ws"])


@router.websocket("/ws/jobs")
async def jobs_websocket(websocket: WebSocket) -> None:
    """Authenticated WebSocket streaming real-time job events from Redis Pub/Sub."""
    settings = get_settings()
    raw_token = websocket.cookies.get(settings.session_cookie_name)
    if not raw_token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    db = get_session_factory()()
    try:
        session = get_active_session_by_token(db, raw_token)
        if session is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        owner_id = session.owner_id
    finally:
        db.close()

    await websocket.accept()
    channel_name = job_events_channel(owner_id)
    client = aioredis.from_url(settings.redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(channel_name)

    try:
        while True:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("type") == "message":
                data = message.get("data")
                if isinstance(data, str):
                    await websocket.send_text(data)
            else:
                await asyncio.sleep(0.2)
    except WebSocketDisconnect:
        logger.debug("WebSocket disconnected for owner %s", owner_id)
    except Exception as exc:
        logger.warning("WebSocket error for owner %s: %s", owner_id, exc)
    finally:
        await pubsub.unsubscribe(channel_name)
        await pubsub.close()
        await client.aclose()
