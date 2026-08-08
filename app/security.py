from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from app.config import get_settings

TOKEN_TTL = timedelta(days=30)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str
    # 'owner' = the real signed-up organizer account. 'guest' = someone who
    # joined a league's live auction as a specific team via /public/... --
    # scoped to the SAME id as the league owner (so every existing
    # owner-filtered query works unchanged), but restricted at the route
    # level to read-only + bidding-as-their-own-team (see dependencies.require_owner).
    role: str = "owner"
    guest_team_id: str | None = None
    guest_team_name: str | None = None


def issue_token(
    user_id: str,
    email: str,
    role: str = "owner",
    guest_team_id: str | None = None,
    guest_team_name: str | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "email": email, "role": role, "iat": now, "exp": now + TOKEN_TTL}
    if role == "guest":
        payload["guestTeamId"] = guest_team_id
        payload["guestTeamName"] = guest_team_name
    return jwt.encode(payload, get_settings().jwt_secret, algorithm="HS256")


def decode_token(token: str) -> AuthenticatedUser:
    """Verify a token this backend issued itself (HS256, our own secret).

    Raises jwt.PyJWTError on any invalid/expired/malformed token; callers
    are expected to translate that into a 401.
    """
    payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    return AuthenticatedUser(
        id=payload["sub"],
        email=payload.get("email", ""),
        role=payload.get("role", "owner"),
        guest_team_id=payload.get("guestTeamId"),
        guest_team_name=payload.get("guestTeamName"),
    )
