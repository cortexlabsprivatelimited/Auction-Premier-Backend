# Schema (verified against the live Supabase project)

Originally written as assumptions before `schema.sql` existed; now confirmed
directly against `information_schema` on the connected project
(`jqzryixspytjhtfahtxq`). One real mismatch was found and fixed in code (see
below) — everything else matched what the API code expects.

All tables carry a `user_id uuid` column (FK to `auth.users.id`, ON not
enforced here — every query still filters explicitly) except `profiles`,
whose PK **is** the user id.

- **profiles** — PK `id`. `name text NULL`, `email text NULL`,
  `created_at timestamptz NOT NULL DEFAULT now()`. Populated by the
  `handle_new_user` trigger from `raw_user_meta_data.name` at signup.
  `name`/`email` are nullable at the DB level — `GET /auth/me` falls back to
  `""` / the JWT's own email if either is null.
- **club_config** — PK `user_id`. `league_name text`, `logo_url text`,
  `default_team_budget int NOT NULL DEFAULT 1000`,
  `configured boolean NOT NULL DEFAULT false`, `updated_at timestamptz`.
- **bid_increment_rules** — PK `id`, unique `(user_id, threshold)` (enforced
  by a real DB constraint). `threshold int`, `increment int`.
- **teams** — PK `id`. `name text NOT NULL`, `total_points int NOT NULL DEFAULT 0`,
  `spent_points int NOT NULL DEFAULT 0`, `created_at timestamptz`.
- **players** — PK `id`. `name text NOT NULL`, `photo_url text NULL`,
  `base_price int NOT NULL DEFAULT 0`, `status text NOT NULL DEFAULT 'available'`,
  `category text NOT NULL DEFAULT 'auction'`, `team_id uuid NULL` (FK -> teams),
  `owner_team_id uuid NULL` (FK -> teams), `sold_price int NULL`, `created_at timestamptz`.
- **auction_state** — PK `user_id`. `current_player_id uuid NULL` (FK -> players),
  `mode text NOT NULL DEFAULT 'bidding'`, `updated_at timestamptz`.
- **bidding_session** — PK `user_id`. `player_id uuid NULL` (FK -> players),
  **`round_id uuid NOT NULL DEFAULT gen_random_uuid()`** — this is the one
  mismatch found: earlier code cleared it to `NULL`, which the real
  `NOT NULL` constraint rejects. Fixed in `auction_service._clear_bidding_session`
  and `data_service.reset_all` to assign a fresh `gen_random_uuid()` instead —
  "no active round" is determined by `player_id IS NULL`, never by `round_id`.
  Also `starting_bid int NOT NULL DEFAULT 0`, `current_bid int NOT NULL DEFAULT 0`,
  `current_bidder_team_id uuid NULL` (FK -> teams), `updated_at timestamptz`.
- **bid_log** — PK `id`. `player_id uuid NOT NULL`, `team_id uuid NOT NULL`,
  `round_id uuid NOT NULL`, `amount int NOT NULL`, `created_at timestamptz`.
- **auction_log** — PK `id`. `player_id uuid NOT NULL`, `player_name text NOT NULL`,
  `team_id uuid NULL`, `team_name text NULL`, `price int NULL`,
  `action text NOT NULL`, `created_at timestamptz`.

`auction_state` and `bidding_session` are one-row-per-user tables managed
via `INSERT ... ON CONFLICT (user_id) DO UPDATE` — confirmed both have
`user_id` as their actual primary key, so this upsert pattern works as written.
