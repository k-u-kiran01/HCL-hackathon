from __future__ import annotations

from app.core.config import settings
from app.core.database import get_db
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.auth.jwt_service import create_access_token, verify_password
from app.ops.deps import get_audit_logger, require_roles
from app.ops.exceptions import OpsDomainError
from app.repositories.ops_repo import OpsRepository
from app.schemas.auth import LoginRequest, LoginResponse, UserOut
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
async def login(
    req: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    repo = OpsRepository()
    audit_logger = get_audit_logger()
    ip_address = request.client.host if request.client else None

    user = await repo.get_user_by_email(db, req.email.strip().lower())
    if (
        user is None
        or not user.is_active
        or not verify_password(req.password, user.password_hash)
    ):
        raise OpsDomainError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
        )

    token, expires_in = create_access_token(
        user_id=user.id,
        email=user.email,
        role=str(user.role),
        secret_key=settings.JWT_SECRET_KEY,
        expires_minutes=int(getattr(settings, "JWT_EXPIRE_MINUTES", 480)),
    )

    await audit_logger.log(
        db,
        actor_type="user",
        actor_id=str(user.id),
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        incident_id=None,
        details={"email": user.email, "role": str(user.role)},
        ip_address=ip_address,
    )
    await db.commit()

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=str(user.role),  # type: ignore[arg-type]
        ),
    )


@router.get("/me", response_model=UserOut)
async def get_me(
    current_user: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
) -> UserOut:
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,  # type: ignore[arg-type]
    )
