import uuid
from dataclasses import dataclass
from pathlib import Path

import jwt

from app.config import get_settings


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: uuid.UUID
    session_id: str
    token_id: str


_public_key: str | None = None


def _load_public_key() -> str:
    global _public_key
    if _public_key is None:
        settings = get_settings()
        _public_key = Path(settings.jwt_public_key_path).read_text()
    return _public_key


def decode_token(token: str) -> AuthenticatedUser:
    settings = get_settings()
    payload = jwt.decode(
        token,
        _load_public_key(),
        algorithms=["RS256"],
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        options={"require": ["sub", "iss", "aud", "exp", "iat"]},
    )
    return AuthenticatedUser(
        user_id=uuid.UUID(payload["sub"]),
        session_id=payload.get("sid", ""),
        token_id=payload.get("jti", ""),
    )
