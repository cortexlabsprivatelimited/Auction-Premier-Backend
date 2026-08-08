# Zoople Backend API Specification

For the Python backend repo. This is the complete, verified contract between
the Vue frontend (this repo) and a Python service that sits in front of
Supabase — **the frontend never talks to Supabase directly**; every read,
write, and live update goes through this API.

Derived directly from the current working frontend (Firebase Realtime
Database version) — every endpoint below maps to a real store action that's
already built, tested, and in use. Nothing here is speculative.

---

## 1. Architecture

```
Vue frontend  <-- REST + WebSocket -->  Python backend  <-- supabase-py -->  Supabase (Postgres + Auth + Storage)
```

- **Auth**: backend wraps Supabase Auth (email/password). It returns Supabase's
  own JWT to the frontend; the frontend sends it back as `Authorization: Bearer <token>`
  on every request.
- **Reads/writes**: plain REST, backend does all Supabase calls.
- **Live sync** (teams/players/current-player/live-bid updates across
  devices): one WebSocket connection per signed-in user. The backend
  subscribes to Postgres changes server-side (via `supabase-py`'s realtime
  client, using the **secret/service_role key**) and re-broadcasts them to
  that user's open WebSocket connection(s). See §7.
- **Multi-tenancy**: every row is scoped by `user_id` (the schema in
  `supabase/schema.sql` already has RLS for this). The backend should still
  filter explicitly by the authenticated user's id in every query — don't
  rely on RLS alone if you're connecting with the service_role key, since
  that key bypasses RLS entirely.

## 2. Conventions

- Base URL: your choice, e.g. `https://api.zoople.app/v1`
- All request/response bodies: JSON, `camelCase` keys (matches what the
  frontend already sends/expects — don't use Postgres's `snake_case` past
  the DB layer).
- All timestamps: ISO 8601 strings (`created_at`/`updated_at` from Postgres,
  serialized as `createdAt`/`updatedAt`).
- All IDs: UUID strings.
- Auth header on every non-public endpoint: `Authorization: Bearer <supabase-jwt>`.

### Standard error shape

Every error response, any endpoint, same envelope:

```json
{
  "error": {
    "code": "INSUFFICIENT_POINTS",
    "message": "Warriors only has 300 points left."
  }
}
```

| HTTP status | when |
|---|---|
| 400 | validation failure (bad input shape, business-rule violation like insufficient points) |
| 401 | missing/invalid/expired token |
| 403 | token valid but acting on another user's resource |
| 404 | resource id not found (or not owned by this user) |
| 409 | conflict (e.g. bidding on a player that's no longer on the block) |
| 500 | unhandled server/DB error |

Known `code` values used below: `VALIDATION_ERROR`, `NOT_FOUND`,
`INSUFFICIENT_POINTS`, `ALREADY_LEADING`, `NO_PLAYER_ON_BLOCK`,
`NO_PLAYERS_AVAILABLE`, `UNAUTHORIZED`.

---

## 3. Entity schemas

```ts
User {
  id: string
  name: string
  email: string
}

ClubConfig {
  leagueName: string
  logoUrl: string | null
  defaultTeamBudget: number
  configured: boolean
  bidIncrementRules: BidIncrementRule[]
  updatedAt: string
}
BidIncrementRule { threshold: number, increment: number }

Team {
  id: string
  name: string
  totalPoints: number
  spentPoints: number
  createdAt: string
}

Player {
  id: string
  name: string
  photoUrl: string | null
  basePrice: number
  status: 'available' | 'sold' | 'unsold'
  category: 'auction' | 'owner'
  teamId: string | null
  ownerTeamId: string | null   // only meaningful when category === 'owner'
  soldPrice: number | null
  createdAt: string
}

AuctionState {
  currentPlayerId: string | null
  mode: 'bidding' | 'owner'
}

BiddingSession {
  playerId: string | null
  roundId: string | null
  startingBid: number
  currentBid: number            // 0 = no bids yet
  currentBidderTeamId: string | null
  nextBidAmount: number         // computed server-side from bidIncrementRules, see §6.5
  bidLog: BidLogEntry[]         // this round only (filtered by roundId)
}
BidLogEntry { id: string, teamId: string, teamName: string, amount: number, createdAt: string }

AuctionLogEntry {
  id: string
  playerId: string
  playerName: string
  teamId: string | null
  teamName: string | null
  price: number | null
  action: 'sold' | 'unsold' | 'owner'
  createdAt: string
}
```

---

## 4. Auth

### `POST /auth/signup`
**Public.** Wraps `supabase.auth.sign_up`.

Request:
```json
{ "name": "Sajith", "email": "sajith@club.com", "password": "..." }
```
Response `201`:
```json
{ "user": { "id": "...", "name": "Sajith", "email": "sajith@club.com" }, "token": "<jwt>" }
```
Notes: the `handle_new_user` trigger in `schema.sql` auto-creates the
`profiles` row from `raw_user_meta_data.name` — pass `name` through Supabase
Auth's signup `data`/`options.data` field, not a separate insert.
Frontend then redirects to the Setup screen (see `/club-config` below).

### `POST /auth/signin`
**Public.** Wraps `supabase.auth.sign_in_with_password`.

Request: `{ "email": "...", "password": "..." }`
Response `200`: same shape as signup.
Errors: `401` `VALIDATION_ERROR` on bad credentials.

### `POST /auth/signout`
**Auth required.** Invalidates the session server-side (`supabase.auth.sign_out`).
Response `204`.

### `GET /auth/me`
**Auth required.** Response `200`: `User`.

---

## 5. Club Config (Setup / Settings screens)

Single row per user (`club_config` table, `user_id` is its PK).

### `GET /club-config`
Response `200`: `ClubConfig`. If the user has never saved one, return the
defaults with `configured: false`:
```json
{ "leagueName": "", "logoUrl": null, "defaultTeamBudget": 1000, "configured": false, "bidIncrementRules": [{"threshold":0,"increment":100},{"threshold":1000,"increment":200}], "updatedAt": null }
```

### `PUT /club-config`
Upserts the full config (Setup's "Finish Setup" and Settings' "Save Changes"
both call this). Sets `configured: true`.

Request:
```json
{
  "leagueName": "MILLITECH Premier League",
  "logoUrl": "https://.../logos/<user_id>/logo.png",
  "defaultTeamBudget": 1500,
  "bidIncrementRules": [{ "threshold": 0, "increment": 100 }, { "threshold": 1000, "increment": 200 }]
}
```
Response `200`: updated `ClubConfig`.
Validation: `defaultTeamBudget >= 1`; each rule `increment >= 1`; rules unique
by `threshold` per user (matches the schema's `unique(user_id, threshold)`).
Implementation: upsert `club_config`, then replace all rows in
`bid_increment_rules` for this user (delete + bulk insert is simplest and
safe inside one transaction).

### `POST /club-config/logo`
Multipart upload. Uploads to Supabase Storage bucket `logos/{user_id}/...`,
returns the public URL — **frontend then calls `PUT /club-config` with that
URL** in `logoUrl`, it does not save itself.

Request: `multipart/form-data`, field `file` (image).
Response `200`: `{ "logoUrl": "https://.../logos/<user_id>/<filename>" }`
Validation: image mime types only, recommend capping at ~2MB and
server-side resizing to something like 320px longest side (the frontend
currently does this client-side before upload; fine to keep doing it there
*and* re-validate size server-side).

---

## 6. Teams

### `GET /teams`
Response `200`: `Team[]`, all teams owned by this user.

### `POST /teams`
Request: `{ "name": "Warriors", "totalPoints": 1500 }`
Response `201`: `Team` (`spentPoints` starts at `0`).
Validation: `name` non-empty (trim), `totalPoints >= 1`.

### `PATCH /teams/{teamId}`
Request (any subset): `{ "name"?: string, "totalPoints"?: number }`
Response `200`: updated `Team`.
Errors: `404` if not found / not owned by caller.

### `DELETE /teams/{teamId}`
Response `204`.
Validation: reject with `409` if any player still has `teamId = teamId`
(frontend already checks roster size before calling this, but the backend
must enforce it too — don't silently orphan players).

---

## 7. Players

### `GET /players`
Query params (all optional): `status`, `category`.
Response `200`: `Player[]`.

### `POST /players`
Request:
```json
{ "name": "Ajas", "photoUrl": null, "basePrice": 0, "category": "auction", "ownerTeamId": null }
```
Response `201`: `Player` (`status` starts `'available'`, `soldPrice: null`).
Validation: `name` non-empty; `category` one of `auction`/`owner`; if
`category === 'owner'`, `ownerTeamId` may be null ("decide later") or a
valid team id owned by this user.

### `POST /players/bulk`
Used by the PDF-import review screen — imports many players in one call.

Request: `{ "players": [ { "name": "...", "photoUrl": "...", "basePrice": 0 }, ... ] }`
Response `201`: `Player[]` (all created, same defaults as single create).
Note: the PDF itself is still parsed **client-side** in the browser
(`pdfjs-dist`) exactly as today — this endpoint just receives the
already-reviewed/edited list. No PDF handling needed in the backend.

### `POST /players/{playerId}/photo`
Same pattern as the club logo upload, bucket `player-photos/{user_id}/...`.
Response `200`: `{ "photoUrl": "..." }`. Frontend follows with `PATCH /players/{id}`.

### `PATCH /players/{playerId}`
Request: any subset of `Player`'s editable fields (`name`, `photoUrl`,
`basePrice`, `category`, `ownerTeamId`).
Response `200`: updated `Player`.
Note: this endpoint is for the Edit-player form only. Status/team/soldPrice
changes must go through the `/auction/*` endpoints below, never a raw PATCH
— that's what keeps `players.spentPoints`/`teams.spentPoints` consistent.

### `DELETE /players/{playerId}`
Response `204`.

### `POST /players/{playerId}/reset-to-pool`
"To Pool" button on the Players screen. If the player is currently `sold`,
this must also refund the owning team's `spentPoints` and drop them from
the roster — same transaction, don't split into two client-driven calls.

Response `200`: updated `Player` (`status: 'available'`, `teamId: null`,
`soldPrice: null`).
Implementation (single DB transaction):
1. Read the player; if `status === 'sold'` and `teamId` set, `UPDATE teams SET spent_points = spent_points - :soldPrice WHERE id = :teamId`.
2. `UPDATE players SET status='available', team_id=null, sold_price=null WHERE id = :playerId`.

---

## 8. Live Auction

### `GET /auction/state`
Response `200`: `AuctionState`.

### `POST /auction/pick-next`
"🎲 Pick Random Player." Picks uniformly at random from players where
`status = 'available' AND category = 'auction'` (owners/icons are **never**
in the random pool — they're presented manually, see below).

Response `200`:
```json
{ "player": Player, "auctionState": AuctionState, "biddingSession": BiddingSession }
```
Response `409` `NO_PLAYERS_AVAILABLE` if the pool is empty.

Implementation — **must be one atomic transaction**, updating all three
together:
1. `auction_state.current_player_id = player.id`, `mode = 'bidding'`
2. `bidding_session` reset: `player_id = player.id`, `round_id = gen_random_uuid()`, `starting_bid = player.base_price`, `current_bid = 0`, `current_bidder_team_id = null`

> This exact atomicity requirement is not optional — the Firebase version of
> this app shipped a real bug where writing `auction_state` and
> `bidding_session` as two separate calls left a window where the UI showed
> a player on stage but the bid session hadn't caught up, so a fast click
> failed with a confusing "no player on the block" error. Do this as a
> single DB transaction (or at minimum both statements in one round trip)
> and that whole bug class disappears.

### `POST /auction/present/{playerId}`
Manually bring a specific player onto the block (used for owner/icon
players, via their card's "🎤 Present on Stage" button — but works for any
player id).

Response `200`: same shape as pick-next.
Business rule: `mode` is derived from the player's `category` —
`'owner'` if `category === 'owner'`, else `'bidding'`. Same atomicity
requirement as pick-next. If `mode === 'owner'`, `bidding_session` for this
user is cleared instead (`player_id = null`, etc.) rather than started.

### `PATCH /auction/mode`
Auctioneer override — flips the current player between live-bidding and
direct owner-assignment, regardless of how they got tagged.

Request: `{ "mode": "bidding" | "owner" }`
Response `200`: `{ "auctionState": AuctionState, "biddingSession": BiddingSession }`
Errors: `409` `NO_PLAYER_ON_BLOCK` if `auction_state.current_player_id` is null.
Same atomicity rule: switching to `'bidding'` re-initializes
`bidding_session` fresh (new `round_id`, `current_bid: 0`); switching to
`'owner'` clears it.

### `POST /auction/sell`
Finalizes a live-bidding round for the current player.

Request: `{ "teamId": "...", "price": 250 }`
Response `200`: `{ "player": Player, "team": Team, "logEntry": AuctionLogEntry }`
Validation (in this order, matching the current frontend exactly):
- `price > 0`, else `400 VALIDATION_ERROR` ("Enter a bid amount greater than zero.")
- `price <= team.totalPoints - team.spentPoints`, else `400 INSUFFICIENT_POINTS`

Implementation — **one transaction**:
1. `UPDATE players SET status='sold', team_id=:teamId, sold_price=:price WHERE id=:currentPlayerId`
2. `UPDATE teams SET spent_points = spent_points + :price WHERE id=:teamId`
3. `INSERT INTO auction_log (player_id, player_name, team_id, team_name, price, action) VALUES (..., 'sold')`
4. Clear `auction_state` (`current_player_id=null`) and `bidding_session` (`player_id=null`) for this user.

### `POST /auction/assign-owner`
Same mechanics as `sell`, for owner/icon mode — no bid war, `price` may be
`0` (free icon slot).

Request: `{ "teamId": "...", "price": 0 }`
Response `200`: same shape as `/auction/sell`.
Validation: `price >= 0` (unlike sell, zero is allowed); still capped at
the team's remaining points if non-zero.
Implementation: identical transaction to `sell`, except `action: 'owner'`
in the `auction_log` insert.

### `POST /auction/mark-unsold`
Request: none (acts on `auction_state.current_player_id`).
Response `200`: `{ "player": Player, "logEntry": AuctionLogEntry }`
Implementation — one transaction:
1. `UPDATE players SET status='unsold', team_id=null, sold_price=null WHERE id=:currentPlayerId`
2. `INSERT INTO auction_log (..., action='unsold', team_id=null, team_name=null, price=null)`
3. Clear `auction_state` + `bidding_session`.

### `POST /auction/undo-last`
Reverses the most recent `auction_log` entry (any action). No request body.

Response `200`: `{ "reversedEntry": AuctionLogEntry, "player": Player }`
Response `200` with `"reversedEntry": null` if there's nothing to undo (log empty) — not an error.
Implementation — one transaction:
1. `SELECT * FROM auction_log WHERE user_id=:uid ORDER BY created_at DESC LIMIT 1 FOR UPDATE`
2. If `action IN ('sold', 'owner')`: `UPDATE teams SET spent_points = spent_points - :price WHERE id=:teamId`
3. `UPDATE players SET status='available', team_id=null, sold_price=null WHERE id=:playerId`
4. `DELETE FROM auction_log WHERE id=:logId`
Note: does **not** touch `auction_state`/`bidding_session` — undo only
applies to a *completed* round; the block is normally already empty when
this is used.

### `GET /auction/log`
Query params: `limit` (default 25).
Response `200`: `AuctionLogEntry[]`, newest first.

---

## 9. Live Bidding

### `GET /bidding/session`
Response `200`: `BiddingSession` (empty/default shape if nothing is on the block).

### `POST /bidding/place`
Places the next raise for the given team on the current player.

Request: `{ "teamId": "..." }`  *(no amount — the server computes it)*

Response `200`: updated `BiddingSession`.
Errors:
- `409 NO_PLAYER_ON_BLOCK` — `bidding_session.player_id` is null
- `409 ALREADY_LEADING` — `teamId === current_bidder_team_id`
- `400 INSUFFICIENT_POINTS` — computed amount exceeds the team's remaining points

**This is the endpoint that most needs correct concurrency handling.**
Implementation:
1. Start a transaction, `SELECT * FROM bidding_session WHERE user_id=:uid FOR UPDATE` (row lock — this serializes concurrent bid requests from different team reps for real, unlike a plain read-then-write).
2. Re-check `player_id` not null and `current_bidder_team_id != teamId` against this locked row (not a value read before the lock).
3. Look up the applicable increment from `bid_increment_rules` for this user: the highest `threshold <= current_bid`, default rule's `threshold = 0`.
4. `amount = current_bid > 0 ? current_bid + step : max(starting_bid, step)`
5. Re-check `amount <= team.total_points - team.spent_points` (fetch team inside the same transaction).
6. `UPDATE bidding_session SET current_bid=:amount, current_bidder_team_id=:teamId`
7. `INSERT INTO bid_log (player_id, team_id, round_id, amount)` using `bidding_session.round_id`
8. Commit.

> The Firebase version of this feature hit a real, reproducible bug where
> its optimistic-concurrency primitive (`runTransaction`) returned stale
> data immediately after a write, and had to be replaced with a plain
> get-then-update — an acceptable but imperfect trade-off there. Postgres's
> `SELECT ... FOR UPDATE` is the *correct* fix for exactly this problem and
> doesn't have that failure mode — use it here rather than copying the
> Firebase workaround.

---

## 10. Data management

### `DELETE /data/reset`
"Clear All Data" button. Deletes **everything** owned by this user: all
rows in `teams`, `players`, `auction_log`, `bid_log`, and resets
`auction_state`/`bidding_session` to empty. Does **not** touch
`club_config` (branding/rules survive a reset) or the user's account itself.

Response `204`.
Frontend note: today's confirm dialog says this affects "everyone
currently viewing this link" (shared-auction wording) — once this is
per-account, update that copy to reflect that it only wipes *this account's*
auction.

---

## 11. Real-time (WebSocket)

### `WS /ws/live`
Auth: pass the JWT as a query param (`?token=...`) or in the first message
after connecting — browsers can't set custom headers on the initial
WebSocket handshake.

On connect, the backend should:
1. Validate the token, extract `user_id`.
2. Subscribe (server-side, using the service_role key) to Postgres change
   events on `teams`, `players`, `auction_state`, `bidding_session`,
   `bid_log`, `auction_log` filtered to `user_id = :uid`.
3. Forward each change to this socket as it arrives.

Message shape (server -> client), one per changed row:
```json
{ "table": "teams", "event": "UPDATE", "record": { "...": "the updated Team" } }
{ "table": "bidding_session", "event": "UPDATE", "record": { "...": "BiddingSession, recomputed" } }
{ "table": "auction_log", "event": "INSERT", "record": { "...": "the new AuctionLogEntry" } }
```
`event` is one of `INSERT` | `UPDATE` | `DELETE` (Postgres's own change type).

The frontend's job on receipt is simple: patch the matching Pinia store's
local array/object with `record` — same shape as today's Firebase
`onValue` listeners, just delivered over this socket instead.

If a full WebSocket fan-out is more than you want to build for v1, the
fallback is short-interval polling (`GET /auction/state` +
`GET /bidding/session` every 1–2s) from the frontend — functionally fine,
just less "live." Say so if you want the API reshaped around that instead
and I'll adjust the frontend polling logic to match.

---

## 12. Frontend action → endpoint map

For cross-checking nothing was missed against the current store code:

| Store action | Endpoint |
|---|---|
| `auth.signUp` | `POST /auth/signup` |
| `auth.signIn` | `POST /auth/signin` |
| `auth.signOut` | `POST /auth/signout` |
| `clubConfig.subscribe` (initial load) | `GET /club-config` (+ WS for live changes) |
| `clubConfig.save` | `PUT /club-config` (+ `POST /club-config/logo` if logo changed) |
| `teams.subscribe` | `GET /teams` (+ WS) |
| `teams.addTeam` | `POST /teams` |
| `teams.updateTeam` | `PATCH /teams/{id}` |
| `teams.removeTeam` | `DELETE /teams/{id}` |
| `teams.unassignPlayer` | *(internal to `players.resetToPool`, not called standalone from the API)* |
| `players.subscribe` | `GET /players` (+ WS) |
| `players.addPlayer` | `POST /players` |
| `players.addPlayers` | `POST /players/bulk` |
| `players.updatePlayer` | `PATCH /players/{id}` |
| `players.removePlayer` | `DELETE /players/{id}` |
| `players.resetToPool` | `POST /players/{id}/reset-to-pool` |
| `players.pickRandomAvailable` | *(folded into `POST /auction/pick-next` server-side)* |
| `auction.subscribe` | `GET /auction/state` + `GET /auction/log` (+ WS) |
| `auction.pickNext` | `POST /auction/pick-next` |
| `auction.presentPlayer` | `POST /auction/present/{playerId}` |
| `auction.setMode` | `PATCH /auction/mode` |
| `auction.sell` | `POST /auction/sell` |
| `auction.assignOwner` | `POST /auction/assign-owner` |
| `auction.markUnsold` | `POST /auction/mark-unsold` |
| `auction.undoLast` | `POST /auction/undo-last` |
| `bidding.subscribe` | `GET /bidding/session` (+ WS) |
| `bidding.placeBid` | `POST /bidding/place` |
| NavBar "Clear All Data" | `DELETE /data/reset` |

Every row in this table has a corresponding section above — nothing in the
current frontend is left unaccounted for.
