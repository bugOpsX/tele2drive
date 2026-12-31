import json
import uuid
from dataclasses import asdict, dataclass
from typing import Literal

from app.core.redis import get_redis_client

LOGIN_STATE_TTL_SECONDS = 600  # 10 minutes


@dataclass
class PendingTelegramLogin:
    phone: str
    phone_code_hash: str
    encrypted_pending_session: str
    stage: Literal["awaiting_code", "awaiting_2fa"] = "awaiting_code"


class TelegramLoginStateStore:
    """Short-lived ephemeral login context stored in Redis (keyed per owner_id)."""

    def _key(self, owner_id: uuid.UUID) -> str:
        return f"tg_login:{owner_id}"

    def save(self, owner_id: uuid.UUID, state: PendingTelegramLogin) -> None:
        client = get_redis_client()
        client.setex(self._key(owner_id), LOGIN_STATE_TTL_SECONDS, json.dumps(asdict(state)))

    def get(self, owner_id: uuid.UUID) -> PendingTelegramLogin | None:
        client = get_redis_client()
        raw = client.get(self._key(owner_id))
        if not raw:
            return None
        data = json.loads(raw)
        return PendingTelegramLogin(**data)

    def clear(self, owner_id: uuid.UUID) -> None:
        client = get_redis_client()
        client.delete(self._key(owner_id))
