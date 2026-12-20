"""工作区语义查询控制器（T15）

/workspace/query/semantic|explain|relationship 三端点（fork OntologyResource
query 子集，D3：application_id 隐式 default 不出 API）。全部只读、门控
ontology:model:read；挂载于 get_routers 头部（域路由先于工厂铁律）。
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from ontology.controllers.workspace.deps import current_application

from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.workspace.workspace import (
    ExplainRequest,
    RelationshipRequest,
    SemanticQueryRequest,
)
from ontology.services.workspace.query_service import (
    ontology_explanation_service,
    ontology_relationship_service,
    ontology_semantic_query_service,
)

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action: Callable[[], Awaitable[Any]]) -> Any:
    """领域异常 → HTTP 状态码（workspace 建模域 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.post("/ontology/applications/{application_name}/workspace/query/semantic")
async def query_semantic(
    schema: SemanticQueryRequest,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:read")),
):
    """受控语义查询（文本检索 + 可选多跳，不接受原始 SPARQL）"""
    return await _run(
        lambda: ontology_semantic_query_service.query(
            schema.query,
            entity_type=schema.entityType,
            limit=schema.limit,
            multi_hop=schema.multiHop,
            max_hops=schema.maxHops,
            include_shared=schema.includeShared,
        )
    )


@router.post("/ontology/applications/{application_name}/workspace/query/explain")
async def explain_entity(
    schema: ExplainRequest,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:read")),
):
    """实体证据链（断言/推理三元组分组，推理附规则推导链）"""
    return await _run(
        lambda: ontology_explanation_service.explain(
            schema.entity, limit=schema.limit, include_shared=schema.includeShared
        )
    )


@router.post("/ontology/applications/{application_name}/workspace/query/relationship")
async def explain_relationship(
    schema: RelationshipRequest,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:read")),
):
    """两实体间带证据路径（BFS 双向，边标 asserted/direction）"""
    return await _run(
        lambda: ontology_relationship_service.explain_relationship(
            schema.from_,
            schema.to,
            max_hops=schema.maxHops,
            limit=schema.limit,
            include_shared=schema.includeShared,
        )
    )
