# DP-Place — Auth Service (FastAPI)
[![Tests](https://github.com/d1pp8/dp-place/actions/workflows/tests.yml/badge.svg)](https://github.com/d1pp8/dp-place/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.13-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791)
![Redis](https://img.shields.io/badge/Redis-7-DC382D)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC)

**Authentication backend for a marketplace, built with async FastAPI.**
Registration, login, JWT access + refresh tokens with **rotation and reuse detection**, logout with token revocation, Redis-based rate limiting, roles and an admin panel.

The auth module is complete and covered by tests; the marketplace part (`products`, seller role) is the next step.

---

## Features

- **Registration & login** — email + password, email normalized to lowercase, passwords hashed with **Argon2**
- **JWT access tokens** (short-lived) and **refresh tokens** (long-lived), each with a `type` claim so one can't be used as the other
- **Refresh-token rotation** — every refresh token can be used **exactly once**; it is stored in Redis by its `jti` and consumed atomically with `GETDEL`
- **Reuse detection** — if an already-used refresh token shows up again (a sign it was stolen), **all sessions of that user are revoked**
- **Logout** — the access token is blacklisted in Redis until it expires; if the client sends its refresh token, that one is revoked too
- **Rate limiting** in Redis — register: 10 per hour per IP, login: 10 per 2 minutes per IP, with a `Retry-After` header
- **Timing-attack protection** — for an unknown email a dummy hash is still verified, so response time doesn't reveal which emails exist
- **Roles** (`user`, `seller`, `admin`) with a reusable `RoleChecker` dependency; extra fields like `role` are ignored on registration
- **Admin panel** (SQLAdmin) at `/admin` — session login, only for active admins
- **Domain exceptions** (`EmailAlreadyExists`, `TokenReuseDetected`, …) mapped to HTTP responses by one global handler
- **Base model mixins** — UUID primary keys, `created_at` / `updated_at`, soft delete


## Refresh-token rotation

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant R as Redis

    C->>API: POST /login (email, password)
    API->>R: SET refresh_token:{user}:{jti1}
    API-->>C: access + refresh (jti1)

    C->>API: POST /refresh (jti1)
    API->>R: GETDEL refresh_token:{user}:{jti1}
    R-->>API: "active" → token is valid, now consumed
    API->>R: SET refresh_token:{user}:{jti2}
    API-->>C: new access + refresh (jti2)

    Note over C,API: An attacker replays the old token
    C->>API: POST /refresh (jti1)
    API->>R: GETDEL … → nothing (already used)
    API->>R: delete refresh_token:{user}:* (all sessions)
    API-->>C: 401 Token reuse detected
```

## Architecture

The code is split into layers, so HTTP, business logic and database access stay independent:

```
router  →  service  →  repository  →  database
(HTTP)     (rules,      (SQL queries     (async SQLAlchemy
            tokens,      only)            + PostgreSQL)
            transactions)
```

| Path                       | Responsibility                                                                              |
| -------------------------- | ------------------------------------------------------------------------------------------- |
| `src/main.py`              | App setup: routers, admin panel, exception handler, `/health`, lifespan (closes DB + Redis) |
| `src/auth/router.py`       | HTTP endpoints only                                                                         |
| `src/auth/service.py`      | Business logic: register, authenticate, refresh rotation, logout; owns the transaction      |
| `src/auth/repository.py`   | Database queries for users                                                                  |
| `src/auth/dependencies.py` | `get_current_user`, `RoleChecker`, dependency wiring                                        |
| `src/core/security.py`     | Argon2 hashing (in a thread, so it doesn't block the event loop), JWT create/decode         |
| `src/core/rate_limit.py`   | Redis rate limiter as a FastAPI dependency                                                  |
| `src/core/models.py`       | UUID / timestamp / soft-delete mixins                                                       |
| `src/core/exceptions.py`   | Domain exceptions with status codes                                                         |
| `src/admin/`               | SQLAdmin authentication and views                                                           |
| `scripts/`                 | CLI: promote a user to admin / demote back to user                                          |
| `alembic/`                 | Database migrations                                                                         |

## API

Base path: `/api/v1/auth` · interactive docs at `/docs`

| Method | Path | Description |
|---|---|---|
| `POST` | `/register` | `{"email", "password"}` (min. 8 chars) → `201` user |
| `POST` | `/login` | OAuth2 form (`username`, `password`) → access + refresh token |
| `POST` | `/refresh` | `{"refresh_token"}` → new access + refresh token (old one becomes invalid) |
| `POST` | `/logout` | Bearer token; optional `{"refresh_token"}` → revokes both |
| `GET` | `/me` | Current user (Bearer token) |
| `GET` | `/health` | Checks PostgreSQL and Redis |

Errors: `401` invalid credentials / token · `403` inactive user · `409` email already registered · `422` invalid input · `429` too many requests.

## Tech stack

Python 3.13 · FastAPI · SQLAlchemy 2 (async) + asyncpg · Alembic · PostgreSQL 16 · Redis 7 · PyJWT · pwdlib (Argon2) · SQLAdmin · pydantic-settings · pytest + pytest-asyncio + httpx · Docker Compose · uv · ruff

## Getting started

**Requirements:** Python 3.13, [uv](https://docs.astral.sh/uv/), Docker.

```bash
git clone https://github.com/d1pp8/dp-place.git
cd dp-place

cp .env.example .env          # fill in DB/Redis settings and secrets
docker compose up -d          # PostgreSQL + Redis
uv sync                       # install dependencies
uv run alembic upgrade head   # create tables
uv run fastapi dev src/main.py
```

Open http://127.0.0.1:8000/docs.

Example `.env` for local development:

```env
POSTGRESQL_HOST=localhost
POSTGRESQL_PORT=5432
POSTGRESQL_USER=postgres
POSTGRESQL_PASS=postgres
POSTGRESQL_NAME=dp_place
REDIS_HOST=localhost
REDIS_PORT=6379
JWT_SECRET_KEY=change-me
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
ADMIN_SESSION_SECRET=change-me-too
```

**Admin access:** register a user, then

```bash
uv run python -m scripts.promotion_to_admin you@example.com
```

and log in at http://127.0.0.1:8000/admin.

## Tests

```bash
docker compose up -d
docker exec dp_place_db createdb -U postgres test_data_base   # once
uv run pytest
```

Tests run against a **separate test database** and **Redis DB 1**. `conftest.py` refuses to start if they point to the real data. Tables are created and dropped around every test.

Covered: registration, duplicate email, ignoring privileged fields (`role`, `is_active`), login, wrong password, rate limiting (including blocking a correct password once the limit is hit), refresh rotation, refresh-token reuse, logout with and without a refresh token.

## Next steps

- Marketplace module: products and seller accounts (`src/products/`, `seller` role already exists)
- Dockerfile for the app itself and a GitHub Actions workflow for tests
- Rate limiting behind a reverse proxy (use the real client IP from `X-Forwarded-For`)
