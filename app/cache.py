import redis
import redis.asyncio

from app.config import settings

redis_client = redis.asyncio.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)


def application_key(application_id):
    return f"application:{application_id}"
