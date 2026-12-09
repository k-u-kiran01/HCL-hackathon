from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.core.config import settings
from app.core.database import get_db
from app.ops.auth.jwt_service import decode_access_token
from app.ops.exceptions import OpsDomainError
from app.repositories.ops_repo import OpsRepository
from fastapi import Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class AuthenticatedUserData:
    id: UUID
    email: str
    full_name: str
    role: str


class JWTAuthProvider:
    """JWT + RBAC authentication provider implementing AuthProviderProtocol."""

    def __init__(self, repo: OpsRepository | None = None) -> None:
        self._repo = repo or OpsRepository()

    async def get_current_user(
        self, token: str, db: AsyncSession
    ) -> AuthenticatedUserData:
        payload = decode_access_token(token, settings.JWT_SECRET_KEY)
        try:
            user_id = UUID(str(payload["sub"]))
        except ValueError as exc:
            raise OpsDomainError(
                status_code=401,
                code="INVALID_TOKEN",
                message="Malformed user identifier in token.",
            ) from exc

        user = await self._repo.get_user_by_id(db, user_id)
        if user is None or not user.is_active:
            raise OpsDomainError(
                status_code=401,
                code="UNAUTHORIZED",
                message="User account not found or inactive.",
            )

        return AuthenticatedUserData(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=str(user.role),
        )

    @staticmethod
    def extract_token(authorization: str | None, token_query: str | None) -> str:
        if authorization:
            parts = authorization.split(" ", 1)
            if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
                return parts[1].strip()
            raise OpsDomainError(
                status_code=401,
                code="INVALID_AUTH_HEADER",
                message="Authorization header must use Bearer scheme.",
            )
        if token_query and token_query.strip():
            return token_query.strip()
        raise OpsDomainError(
            status_code=401,
            code="AUTHENTICATION_REQUIRED",
            message="Missing Bearer token or query token.",
        )

    def require_roles(self, *allowed_roles: str) -> Any:
        provider = self

        async def _dependency(
            authorization: str | None = Header(default=None),
            token: str | None = Query(default=None),
            db: AsyncSession = Depends(get_db),
        ) -> AuthenticatedUserData:
            raw_token = provider.extract_token(authorization, token)
            user = await provider.get_current_user(raw_token, db)
            if allowed_roles and user.role not in allowed_roles:
                raise OpsDomainError(
                    status_code=403,
                    code="FORBIDDEN",
                    message=(
                        f"Role '{user.role}' is not authorized for this action. "
                        f"Allowed roles: {', '.join(allowed_roles)}."
                    ),
                    details={
                        "user_role": user.role,
                        "allowed_roles": list(allowed_roles),
                    },
                )
            return user

        return _dependency
