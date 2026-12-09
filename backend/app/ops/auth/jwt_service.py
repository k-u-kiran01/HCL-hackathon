from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import bcrypt
import jwt
from app.ops.exceptions import OpsDomainError


def hash_password(password: str) -> str:
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def create_access_token(
    *,
    user_id: UUID,
    email: str,
    role: str,
    secret_key: str,
    expires_minutes: int = 480,
) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    expires_in = expires_minutes * 60
    exp = now + timedelta(seconds=expires_in)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret_key, algorithm="HS256")
    return token, expires_in


def decode_access_token(token: str, secret_key: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, secret_key, algorithms=["HS256"])
        if not payload.get("sub"):
            raise OpsDomainError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Token missing subject claim.",
            )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise OpsDomainError(
            status_code=401,
            code="TOKEN_EXPIRED",
            message="Access token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise OpsDomainError(
            status_code=401,
            code="INVALID_TOKEN",
            message="Invalid authentication token.",
        ) from exc
