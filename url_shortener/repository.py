import hashlib

from url_shortener.redis_client import RedisClient


class CollisionLimitError(Exception):
    pass


def make_base_code(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:6]


class LinkRepository:
    def __init__(self, redis_client: RedisClient, max_attempts: int = 100) -> None:
        self._redis = redis_client
        self._max_attempts = max_attempts

    async def create(self, url: str) -> str:
        base_code = make_base_code(url)
        for attempt in range(self._max_attempts):
            candidate = base_code if attempt == 0 else f"{base_code}-{attempt}"
            key = f"link:{candidate}"
            if await self._redis.set_if_absent(key, url):
                return candidate
            existing = await self._redis.get(key)
            if existing == url:
                return candidate
        raise CollisionLimitError("Unable to allocate unique short code")

    async def get_url(self, code: str) -> str | None:
        return await self._redis.get(f"link:{code}")
