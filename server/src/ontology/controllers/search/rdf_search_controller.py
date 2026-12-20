"""语义检索三端点（OM RdfResource 契约形态，C7 D1）

路径含 rdf 前缀但无 RDF 依赖——pgvector 承接（design D1/D2）。
权限 `ontology:asset:read` + 读审计（design D7）。
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from framework.permission.audit_writer import write_audit
from iam.dependencies import get_current_user_id, require_permission
from ontology.services.search.semantic_search_service import semantic_search_service

router = APIRouter()


@router.get("/rdf/search/semantic")
async def semantic_search(
    q: str = Query(..., description="自然语言检索词"),
    entityType: str | None = Query(None, description="实体类型过滤"),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    result = await semantic_search_service.semantic_search(
        session, q, entityType, limit=limit, offset=offset
    )
    await write_audit(
        session=session,
        business_domain="ontology",
        operation_type="read",
        resource_type="semantic_search",
        resource_name=q,
    )
    return result


@router.get("/rdf/search/similar/{entityType}/{entityId}")
async def similar_entities(
    entityType: str,
    entityId: str,
    limit: int = Query(10, ge=1, le=50),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    result = await semantic_search_service.similar_entities(
        session, entityType, entityId, limit=limit
    )
    await write_audit(
        session=session,
        business_domain="ontology",
        operation_type="read",
        resource_type="similar_search",
        resource_name=f"{entityType}/{entityId}",
    )
    return result


@router.get("/rdf/search/recommendations/{userId}")
async def recommendations(
    userId: str,
    limit: int = Query(10, ge=1, le=50),
    session: AsyncSession = Depends(get_db_session),
    current_user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    result = await semantic_search_service.recommendations(session, userId, limit=limit)
    await write_audit(
        session=session,
        business_domain="ontology",
        operation_type="read",
        resource_type="recommendations",
        resource_name=userId,
        detail={"operator": current_user_id},
    )
    return result


@router.get("/rdf/search/termSuggestions/{entityType}/{entityId}")
async def term_suggestions(
    entityType: str,
    entityId: str,
    limit: int = Query(10, ge=1, le=50),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    """资产术语建议（C14 D1）：实体向量 seed → glossaryTerm 候选"""
    result = await semantic_search_service.term_suggestions(
        session, entityType, entityId, limit=limit
    )
    await write_audit(
        session=session,
        business_domain="ontology",
        operation_type="read",
        resource_type="term_suggestions",
        resource_name=f"{entityType}/{entityId}",
    )
    return result
