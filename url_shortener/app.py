import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

from url_shortener.redis_client import RedisClient
from url_shortener.repository import CollisionLimitError, LinkRepository


class LinkCreate(BaseModel):
    url: HttpUrl


class LinkCreated(BaseModel):
    code: str
    short_url: str


class LinkInfo(BaseModel):
    code: str
    url: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    base_url = os.getenv("BASE_URL", "http://localhost:8080").rstrip("/")
    redis_client = RedisClient(redis_url)
    app.state.redis_client = redis_client
    app.state.repository = LinkRepository(redis_client)
    app.state.base_url = base_url
    try:
        yield
    finally:
        await redis_client.close()


app = FastAPI(title="URL Shortener", version="0.1.0", lifespan=lifespan)


@app.post("/links", status_code=status.HTTP_201_CREATED, response_model=LinkCreated)
async def create_link(payload: LinkCreate, request: Request) -> LinkCreated:
    url = str(payload.url)
    repo: LinkRepository = request.app.state.repository
    try:
        code = await repo.create(url)
    except CollisionLimitError as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to generate unique code",
        ) from err
    return LinkCreated(code=code, short_url=f"{request.app.state.base_url}/{code}")


@app.get("/links/{code}", response_model=LinkInfo)
async def get_link(code: str, request: Request) -> LinkInfo:
    repo: LinkRepository = request.app.state.repository
    url = await repo.get_url(code)
    if url is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found")
    return LinkInfo(code=code, url=url)


@app.get("/{code}")
async def redirect_link(code: str, request: Request) -> RedirectResponse:
    repo: LinkRepository = request.app.state.repository
    url = await repo.get_url(code)
    if url is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found")
    return RedirectResponse(url=url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
