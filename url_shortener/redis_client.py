import redis.asyncio as redis


class RedisClient:
    def __init__(self, redis_url: str) -> None:
        self._client = redis.from_url(redis_url, decode_responses=True)

    async def get(self, key: str) -> str | None:
        return await self._client.get(key)

    async def set_if_absent(self, key: str, value: str) -> bool:
        result = await self._client.set(key, value, nx=True)
        return bool(result)

    async def close(self) -> None:
        await self._client.aclose()
