# Лабораторная работа 4. Сервис сокращения ссылок на FastAPI и Redis

Автор: Даниил Шарманов

Асинхронный HTTP-сервис на FastAPI и Redis для создания коротких ссылок и перенаправления по ним.

## Структура проекта

- `url_shortener/redis_client.py` - асинхронная обертка над `redis.asyncio` (`get`, `set_if_absent` через `SET ... NX`, `close`)
- `url_shortener/repository.py` - генерация кода (первые 6 hex-символов SHA-256 от URL), хранение по ключу `link:{code}`, обработка повторной отправки и коллизий через суффиксы `-1`, `-2` и т.д.
- `url_shortener/app.py` - приложение FastAPI с `lifespan`, Pydantic-моделями и тремя маршрутами (`POST /links`, `GET /links/{code}`, `GET /{code}`)
- `tests/test_links.py` - автоматические тесты на `pytest` и `TestClient`
- `Dockerfile`, `compose.yaml`, `.dockerignore` - контейнеризация приложения и Redis
- `pyproject.toml`, `uv.lock`, `.python-version` - зависимости под управлением `uv` (Python 3.11)

## Переменные окружения

- `REDIS_URL` - строка подключения к Redis (по умолчанию `redis://localhost:6379/0`, в Docker Compose задается `redis://redis:6379/0`)
- `BASE_URL` - базовый адрес для формирования `short_url` (по умолчанию `http://localhost:8080`)

## Запуск через Docker Compose

```bash
docker compose up --build -d
docker compose ps
```

Swagger UI открывается по адресу `http://localhost:8080/docs`.

Остановка стенда:

```bash
docker compose down
```

## Локальный запуск без Docker Compose

```bash
uv sync --locked
docker run --rm -d --name shortener-redis -p 127.0.0.1:6379:6379 redis:7-alpine
uv run uvicorn url_shortener.app:app --reload --port 8080
```

## Примеры запросов и проверка API

Создание ссылки:

```bash
curl -s -X POST http://localhost:8080/links \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.org/"}'
```

Ответ `201`:

```json
{"code":"8198d1","short_url":"http://localhost:8080/8198d1"}
```

Проверка записи в Redis:

```bash
docker compose exec redis redis-cli GET link:8198d1
```

Вывод: `https://example.org/`.

Получение URL по коду:

```bash
curl -s http://localhost:8080/links/8198d1
```

Ответ `200`:

```json
{"code":"8198d1","url":"https://example.org/"}
```

Перенаправление:

```bash
curl -i http://localhost:8080/8198d1
```

Ответ `307 Temporary Redirect` с заголовком `location: https://example.org/`.

Проверка сохранности после перезапуска приложения:

```bash
docker compose restart app
curl -i http://localhost:8080/8198d1
```

Ссылка продолжает отдавать `307` и `location: https://example.org/`.

Ошибки `404` и `422`:

```bash
curl -i http://localhost:8080/links/no-such-code
curl -i http://localhost:8080/no-such-code
curl -i -X POST http://localhost:8080/links -H "Content-Type: application/json" -d '{"url":"example"}'
```

Оба несуществующих маршрута возвращают `404`, некорректный URL возвращает `422`.

## Воспроизведение сценария коллизии

Для адреса `https://example.org/test-collision` первые 6 символов SHA-256 равны `8a2bff`.

1. Заранее занять этот ключ в Redis другим URL:

```bash
docker compose exec redis redis-cli SET link:8a2bff "https://occupied.example.org/"
```

2. Отправить запрос на создание ссылки для `https://example.org/test-collision`:

```bash
curl -s -X POST http://localhost:8080/links \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.org/test-collision"}'
```

Ожидаемый ответ `201`:

```json
{"code":"8a2bff-1","short_url":"http://localhost:8080/8a2bff-1"}
```

3. Убедиться, что оба кода работают и прежняя запись не перезаписалась:

```bash
curl -s http://localhost:8080/links/8a2bff-1
curl -s http://localhost:8080/links/8a2bff
```

Результат:
- `GET /links/8a2bff-1` -> `{"code":"8a2bff-1","url":"https://example.org/test-collision"}`
- `GET /links/8a2bff` -> `{"code":"8a2bff","url":"https://occupied.example.org/"}`

## Запуск тестов на pytest

Тесты используют отдельный контейнер Redis на порту `6380` и базу `15` (`redis://localhost:6380/15`), чтобы не трогать данные основного стенда:

```bash
docker run --rm -d --name shortener-test-redis -p 127.0.0.1:6380:6379 redis:7-alpine
docker exec shortener-test-redis redis-cli PING
uv run --locked pytest -q
docker stop shortener-test-redis
```

Результат прогона:

```text
tests/test_links.py::test_create_and_get_link PASSED                     [ 14%]
tests/test_links.py::test_redirect PASSED                                [ 28%]
tests/test_links.py::test_invalid_input[payload0] PASSED                 [ 42%]
tests/test_links.py::test_invalid_input[payload1] PASSED                 [ 57%]
tests/test_links.py::test_unknown_code PASSED                            [ 71%]
tests/test_links.py::test_repeat_request_returns_same_code PASSED        [ 85%]
tests/test_links.py::test_collision_adds_suffix_and_preserves_existing PASSED [100%]
7 passed in 3.24s
```
