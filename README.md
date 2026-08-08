# Zoople Backend

Python/FastAPI service that sits in front of Supabase for the Zoople auction
app. The Vue frontend never talks to Supabase directly — every read, write,
and live update goes through this API. Full contract: [API_SPEC.md](API_SPEC.md).
Assumed Postgres table/column names (schema itself lives elsewhere): see
[SCHEMA_ASSUMPTIONS.md](SCHEMA_ASSUMPTIONS.md).

## Setup

```bash
uv sync
cp .env.example .env   # fill in your Supabase project's values
uv run uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for the interactive API docs.

## Tests

```bash
uv run pytest
```

Unit tests only — no live Supabase project is required to run them. They
cover pure logic (bid increment lookup, camelCase schema conversion, error
envelope shape), not full request/DB integration.

## Architecture notes

- **Auth / Storage / Realtime subscription**: via the official `supabase-py`
  client.
- **Everything else** (teams, players, club config, auction state, bidding,
  logs): raw `asyncpg` against the Supabase Postgres connection string, so
  that multi-step operations can run as real transactions with
  `SELECT ... FOR UPDATE` where the spec requires it (see §8/§9 of
  API_SPEC.md). `supabase-py`'s PostgREST client can't do either.
- Both the direct Postgres connection and the service_role key bypass Row
  Level Security, so every query filters `WHERE user_id = :uid` explicitly.
