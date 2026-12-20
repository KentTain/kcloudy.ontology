"""探索检索端点（OM /search/query 契约形态）"""

import json

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from iam.dependencies import require_permission
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityValidationError
from ontology.services.search.search_service import search_service

router = APIRouter()


def _parse_filter_json(raw: str | None) -> dict | None:
    """ES query_filter/post_filter query 串 → dict（空/坏串容忍为无过滤）"""
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


@router.post("/search/query", response_class=ORJSONResponse)
async def search_query(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    q = body.get("q") or ""
    query_filter = body.get("queryFilter") or body.get("query_filter")
    limit = int(body.get("limit", 10))
    offset = int(body.get("offset", 0))
    include_top_hit = bool(body.get("includeTopHit") or body.get("include_top_hit"))
    try:
        result = await search_service.search(
            session, q, query_filter, limit=limit, offset=offset
        )
        # q 透传分面（E2E 2026-09-30）：消除命中与分面口径脱钩
        facets = await search_service.facets(session, query_filter, q=q)
    except EntityValidationError as error:
        # C10 余项 B2：结构化 queryFilter 显式契约 fail-loud（平面未知键仍静默忽略）
        raise HTTPException(status_code=400, detail=str(error)) from error
    response: dict = {
        "data": result["data"],
        "paging": result["paging"],
        "facets": facets,
    }
    # OM 2.0.7 include_top_hit：请求开启且命中非空时追加 topHit（首条完整实体）
    if include_top_hit and result["data"]:
        response["topHit"] = result["data"][0]
    return response


@router.get("/search/query", response_class=ORJSONResponse)
async def search_query_get(
    session: AsyncSession = Depends(get_db_session),
    q: str = Query(default=""),
    index: str | None = Query(default=None),
    offset: int = Query(default=0, alias="from", ge=0),
    # Alon 聚合查询普遍 size=0（仅取 aggregations）——允许 0；service 侧 limit=0 自然返回空 hits
    limit: int = Query(default=10, alias="size", ge=0, le=1000),
    deleted: str = Query(default="false"),
    query_filter: str | None = Query(default=None),
    post_filter: str | None = Query(default=None),
    include_top_hit: bool = Query(default=False, alias="include_top_hit"),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    """S1：OM GET /search/query 契约（Alon 前端消费面）

    - from/size → offset/limit；query_filter/post_filter 为 JSON 串（ES bool
      信封，must 与 post 并集）；deleted=true 放宽软删过滤
    - 响应 ES 形态：hits.hits[]._source + total.value + aggregations
      （entityType/serviceType/service/database/databaseSchema 桶）
    - sort_field/sort_order、track_total_hits、fetch_source、
      include/exclude_source_fields 暂不生效（默认排序与全量 _source）
    """
    merged_filter: dict | None = None
    for raw in (query_filter, post_filter):
        parsed = _parse_filter_json(raw)
        if parsed is None:
            continue
        if merged_filter is None:
            merged_filter = parsed
        else:
            # 简并合并：ES 信封 must 列表拼接
            left = merged_filter.setdefault("query", {}).setdefault("bool", {}).setdefault("must", [])
            right = parsed.get("query", {}).get("bool", {}).get("must", [])
            if isinstance(left, list) and isinstance(right, list):
                left.extend(right)
    try:
        result = await search_service.search(
            session,
            q,
            merged_filter,
            limit=limit,
            offset=offset,
            index=index,
            include_deleted=deleted.lower() == "true",
            serializer="es",
        )
        aggregations = await search_service.es_aggregations(
            session, merged_filter, q=q, index=index
        )
    except EntityValidationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    hits = [
        {"_id": str(source.get("id", "")), "_source": source}
        for source in result["data"]
    ]
    response: dict = {
        # relation 为 ES 7.x 必填契约——vendored ometa ESResponse pydantic 校验缺它即崩，血缘阶段随之跳过
        "hits": {"total": {"value": result["total"], "relation": "eq"}, "hits": hits},
        "aggregations": aggregations,
    }
    # OM 2.0.7 include_top_hit：开启且命中非空时追加 topHit（ES 形态首条）
    if include_top_hit and hits:
        response["topHit"] = hits[0]
    return response
