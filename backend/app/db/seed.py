"""Idempotent startup/CLI database seeder for users, topology, and baseline knowledge."""

import asyncio
import bcrypt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_factory
from app.core.logging import configure_logging, get_logger
from app.db.models import (
    DependencyType,
    KnowledgeArticle,
    Service,
    ServiceDependency,
    ServiceTier,
    User,
    UserRole,
)
from app.fixtures.seed_topology import (
    BASELINE_KNOWLEDGE_ARTICLE,
    SEED_DEPENDENCIES,
    SEED_SERVICES,
)

logger = get_logger(__name__)

DEMO_USERS: list[tuple[str, str, UserRole]] = [
    ("viewer@warroom.local", "War Room Viewer", UserRole.VIEWER),
    ("responder@warroom.local", "On-Call Responder", UserRole.RESPONDER),
    ("approver@warroom.local", "Incident Commander", UserRole.APPROVER),
    ("admin@warroom.local", "Platform Admin", UserRole.ADMIN),
]


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


async def seed_all(db: AsyncSession) -> dict[str, int]:
    """Idempotently seed demo users, services, service dependencies, and baseline knowledge."""
    counts = {"users": 0, "services": 0, "dependencies": 0, "knowledge_articles": 0}

    # 1. Seed demo users
    for email, full_name, role in DEMO_USERS:
        existing_user = await db.scalar(select(User).where(User.email == email))
        if existing_user is None:
            db.add(
                User(
                    email=email,
                    full_name=full_name,
                    password_hash=_hash_password("warroom123"),
                    role=role,
                    is_active=True,
                )
            )
            counts["users"] += 1

    # 2. Seed services
    services_by_name: dict[str, Service] = {}
    for svc_def in SEED_SERVICES:
        existing_svc = await db.scalar(select(Service).where(Service.name == svc_def["name"]))
        if existing_svc is None:
            svc = Service(
                name=svc_def["name"],
                display_name=svc_def["display_name"],
                tier=ServiceTier(svc_def["tier"]),
                owner_team=svc_def["owner_team"],
                repository_url=svc_def["repository_url"],
                current_version=svc_def["current_version"],
                replicas=svc_def["replicas"],
                metadata_json=svc_def["metadata_json"],
            )
            db.add(svc)
            await db.flush()
            services_by_name[svc.name] = svc
            counts["services"] += 1
        else:
            services_by_name[existing_svc.name] = existing_svc

    await db.flush()

    # 3. Seed directed service dependencies
    for src_name, dst_name, dep_type, is_critical in SEED_DEPENDENCIES:
        src_svc = services_by_name[src_name]
        dst_svc = services_by_name[dst_name]
        dep_enum = DependencyType(dep_type)
        existing_dep = await db.scalar(
            select(ServiceDependency).where(
                ServiceDependency.source_service_id == src_svc.id,
                ServiceDependency.target_service_id == dst_svc.id,
                ServiceDependency.dependency_type == dep_enum,
            )
        )
        if existing_dep is None:
            db.add(
                ServiceDependency(
                    source_service_id=src_svc.id,
                    target_service_id=dst_svc.id,
                    dependency_type=dep_enum,
                    is_critical=is_critical,
                )
            )
            counts["dependencies"] += 1

    # 4. Seed baseline historical knowledge article
    existing_ka = await db.scalar(
        select(KnowledgeArticle).where(
            KnowledgeArticle.title == BASELINE_KNOWLEDGE_ARTICLE["title"]
        )
    )
    if existing_ka is None:
        db.add(KnowledgeArticle(**BASELINE_KNOWLEDGE_ARTICLE))
        counts["knowledge_articles"] += 1

    await db.commit()
    logger.info("Database seed completed: %s", counts)
    return counts


async def _run_cli() -> None:
    configure_logging()
    factory = get_session_factory()
    async with factory() as session:
        await seed_all(session)


if __name__ == "__main__":
    asyncio.run(_run_cli())
