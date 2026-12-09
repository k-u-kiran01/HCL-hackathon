from __future__ import annotations

from uuid import UUID

from app.core.database import get_db
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.deps import (
    get_audit_logger,
    get_sse_broker,
    get_vector_search,
    require_roles,
)
from app.ops.exceptions import OpsDomainError
from app.ops.knowledge.postmortem_service import PostmortemService
from app.repositories.ops_repo import OpsRepository
from app.schemas.common import PaginatedResponse
from app.schemas.ops import (
    KnowledgeArticleOut,
    KnowledgeSearchResponse,
    PostmortemResponse,
)
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1", tags=["knowledge"])


@router.get("/knowledge", response_model=PaginatedResponse[KnowledgeArticleOut])
async def list_knowledge_articles(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[KnowledgeArticleOut]:
    repo = OpsRepository()
    articles, total = await repo.list_knowledge_articles(db, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[KnowledgeArticleOut.model_validate(a) for a in articles],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/knowledge/search", response_model=KnowledgeSearchResponse)
async def search_knowledge_articles(
    q: str = Query(..., min_length=1),
    service: str | None = Query(default=None),
    top_k: int = Query(default=5, ge=1, le=20),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeSearchResponse:
    pm_service = PostmortemService(vector_search=get_vector_search())
    items = await pm_service.search_knowledge(db, query=q, service=service, top_k=top_k)
    return KnowledgeSearchResponse(query=q, items=items, total=len(items))


@router.get("/knowledge/{article_id}", response_model=KnowledgeArticleOut)
async def get_knowledge_article(
    article_id: UUID,
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeArticleOut:
    repo = OpsRepository()
    article = await repo.get_knowledge_article(db, article_id)
    if article is None:
        raise OpsDomainError(
            status_code=404,
            code="KNOWLEDGE_ARTICLE_NOT_FOUND",
            message=f"Knowledge article {article_id} not found.",
        )
    return KnowledgeArticleOut.model_validate(article)


@router.post(
    "/incidents/{incident_id}/postmortem",
    response_model=PostmortemResponse,
    status_code=201,
)
async def generate_postmortem(
    incident_id: UUID,
    request: Request,
    user: AuthenticatedUserData = Depends(
        require_roles("responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> PostmortemResponse:
    pm_service = PostmortemService(vector_search=get_vector_search())
    (
        article,
        artifact_id,
        incident_status,
        warning,
    ) = await pm_service.generate_postmortem(
        db,
        incident_id=incident_id,
        user=user,
        sse_broker=get_sse_broker(),
        audit_logger=get_audit_logger(),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return PostmortemResponse(
        article=KnowledgeArticleOut.model_validate(article),
        artifact_id=artifact_id,
        incident_status=incident_status,
        warning=warning,
    )
