"""血缘端点（OM /lineage 契约形态：PUT 加边 / DELETE 删边）"""

from fastapi import APIRouter, Body, HTTPException, Query, Response
from fastapi.responses import ORJSONResponse, PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from fastapi import Depends
from iam.dependencies import require_permission
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.lineage.fk_candidate_service import fk_candidate_service
from ontology.services.lineage.lineage_service import lineage_service, normalize_edge_details

router = APIRouter()


@router.put("/lineage", response_class=ORJSONResponse)
async def put_lineage_edge(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """添加/更新血缘边（幂等）；OM AddLineageRequest 契约（edge.fromEntity/toEntity）
    与自研形态（from/to 携带 collection 与 id/FQN）双兼容

    OM 形态为 vendor 血缘 sink 写边路径（metadata_rest.write_lineage -> ometa
    add_lineage -> PUT /v1/lineage），自研形态为血缘编辑器手工加边。
    """
    om_edge = body.get("edge")
    if isinstance(om_edge, dict):
        from_entity = om_edge.get("fromEntity") or {}
        to_entity = om_edge.get("toEntity") or {}
        from_ref = str(from_entity.get("id") or from_entity.get("fullyQualifiedName") or "")
        to_ref = str(to_entity.get("id") or to_entity.get("fullyQualifiedName") or "")
        if not (from_ref and to_ref):
            raise HTTPException(
                status_code=400,
                detail="edge.fromEntity/toEntity 均需提供 id 或 fullyQualifiedName",
            )
        return await _put_lineage_edge(
            session,
            from_collection=str(from_entity.get("type") or "table"),
            from_ref=from_ref,
            to_collection=str(to_entity.get("type") or "table"),
            to_ref=to_ref,
            details=om_edge.get("lineageDetails") or {},
            infer_pipeline=True,
            skip_self_edge=True,
        )
    from_collection = body.get("from", {}).get("collection") or body.get("fromCollection")
    from_ref = body.get("from", {}).get("id") or body.get("from", {}).get("fqn") or body.get("fromRef")
    to_collection = body.get("to", {}).get("collection") or body.get("toCollection")
    to_ref = body.get("to", {}).get("id") or body.get("to", {}).get("fqn") or body.get("toRef")
    return await _put_lineage_edge(
        session,
        from_collection=from_collection,
        from_ref=from_ref,
        to_collection=to_collection,
        to_ref=to_ref,
        details=body,
    )


@router.put(
    "/lineage/{from_entity}/name/{from_fqn}/{to_entity}/name/{to_fqn}",
    response_class=ORJSONResponse,
)
async def put_lineage_edge_by_name(
    from_entity: str,
    from_fqn: str,
    to_entity: str,
    to_fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """添加/更新血缘边（OM add_lineage_by_name 契约：URL 定位两端，body=LineageDetails）"""
    return await _put_lineage_edge(
        session,
        from_collection=from_entity,
        from_ref=from_fqn,
        to_collection=to_entity,
        to_ref=to_fqn,
        details=body,
        infer_pipeline=True,
        skip_self_edge=True,
    )


async def _put_lineage_edge(
    session: AsyncSession,
    *,
    from_collection: str | None,
    from_ref: str | None,
    to_collection: str | None,
    to_ref: str | None,
    details: dict,
    infer_pipeline: bool = False,
    skip_self_edge: bool = False,
) -> dict:
    """加边公共路径：details 为 LineageDetails 形状（OM 契约）或自研 body 键位

    infer_pipeline：程序化写边（vendor 血缘 sink）不携带 pipeline 引用，而平台
    血缘视图按「管道驱动边」过滤——缺省时按 from 实体所属服务归因血缘管线；
    手工加边保持无 pipeline 语义不归因。

    skip_self_edge：OM 契约路径（vendor 血缘 sink）对同表自读写语句（INSERT..
    SELECT FROM 同表）会提出自环边——自环边无信息量，静默跳过返回 200 skipped
    消除 vendor 侧 409 ERROR 噪音；自研编辑路径保持 409 显式提示。
    """
    if not (from_collection and from_ref and to_collection and to_ref):
        raise HTTPException(
            status_code=400,
            detail="from/to 均需提供 collection 与 id 或 fqn",
        )
    if skip_self_edge and from_collection == to_collection and str(from_ref) == str(to_ref):
        return {"skipped": "self-loop edge ignored", "from": str(from_ref), "to": str(to_ref)}
    pipeline = details.get("pipeline")
    if pipeline:
        pipeline = await _run(
            lambda: lineage_service._resolve_pipeline_ref(session, pipeline)
        )
    elif infer_pipeline:
        from_entity = await _run(
            lambda: lineage_service._resolve(session, from_collection, from_ref)
        )
        pipeline = await lineage_service._infer_pipeline_ref(session, from_entity)
    edge = await _run(
        lambda: lineage_service.add_edge(
            session,
            from_collection=from_collection,
            from_ref=from_ref,
            to_collection=to_collection,
            to_ref=to_ref,
            description=details.get("description"),
            columns=details.get("columns"),
            columns_lineage=details.get("columnsLineage"),
            sql_query=details.get("sqlQuery"),
            pipeline=pipeline,
            source=details.get("source"),
        )
    )
    return {
        "fromId": edge.from_id,
        "toId": edge.to_id,
        "relation": edge.relation,
        "edgeJson": normalize_edge_details(edge.edge_json),
    }


@router.post("/lineage/hydrate", response_class=ORJSONResponse)
async def hydrate_lineage_entities(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """血缘实体批量详情：{entities, fields?, include?} → {entitiesByType, droppedCount}"""
    if not isinstance(body.get("entities"), list):
        raise HTTPException(status_code=400, detail="entities 必须为数组")
    return await _run(
        lambda: lineage_service.hydrate_entities(
            session,
            entities=body.get("entities"),
            fields=body.get("fields"),
            include_deleted=body.get("include") in ("deleted", "all"),
        )
    )


@router.delete("/lineage/source/name/{entity_type}/{entity_fqn}/type/{lineage_source}")
async def remove_lineage_by_source_name(
    entity_type: str,
    entity_fqn: str,
    lineage_source: str,
    session: AsyncSession = Depends(get_db_session),
    pipelineFQN: str | None = None,
):
    """按来源清理入边（by-name，含软删实体）：恒 200 空体"""
    await _run(
        lambda: lineage_service.remove_edges_by_source(
            session,
            collection=entity_type,
            ref=entity_fqn,
            lineage_source=lineage_source,
            pipeline_fqn=pipelineFQN,
        )
    )
    return Response(status_code=200)


@router.delete("/lineage/{entity_type}/{entity_id}/type/{lineage_source}")
async def remove_lineage_by_source(
    entity_type: str,
    entity_id: str,
    lineage_source: str,
    session: AsyncSession = Depends(get_db_session),
    pipelineFQN: str | None = None,
):
    """按来源清理入边（by-id）：恒 200 空体"""
    await _run(
        lambda: lineage_service.remove_edges_by_source(
            session,
            collection=entity_type,
            ref=entity_id,
            lineage_source=lineage_source,
            pipeline_fqn=pipelineFQN,
        )
    )
    return Response(status_code=200)


@router.delete("/lineage/{from_collection}/{from_ref}/{to_collection}/{to_ref}", response_class=ORJSONResponse)
async def delete_lineage_edge(
    from_collection: str,
    from_ref: str,
    to_collection: str,
    to_ref: str,
    session: AsyncSession = Depends(get_db_session),
):
    await _run(
        lambda: lineage_service.remove_edge(
            session,
            from_collection=from_collection,
            from_ref=from_ref,
            to_collection=to_collection,
            to_ref=to_ref,
        )
    )
    return {"deleted": True}


@router.get("/lineage/getLineageEdge/{from_id}/{to_id}", response_class=ORJSONResponse)
async def get_lineage_edge_by_ids(
    from_id: str,
    to_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    """边细节读取（by-id）：返回 {"edge": LineageDetails}，边不存在 404"""
    edge = await _run(
        lambda: lineage_service.get_edge_details_by_ids(session, from_id=from_id, to_id=to_id)
    )
    return {"edge": edge}


@router.get(
    "/lineage/getLineageEdge/{from_entity}/name/{from_fqn}/{to_entity}/name/{to_fqn}",
    response_class=ORJSONResponse,
)
async def get_lineage_edge_by_name(
    from_entity: str,
    from_fqn: str,
    to_entity: str,
    to_fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    """边细节读取（by-name）：两端实体解析 404 语义"""
    edge = await _run(
        lambda: lineage_service.get_edge_details(
            session,
            from_collection=from_entity,
            from_ref=from_fqn,
            to_collection=to_entity,
            to_ref=to_fqn,
        )
    )
    return {"edge": edge}


@router.patch("/lineage/{from_entity}/{from_id}/{to_entity}/{to_id}", response_class=ORJSONResponse)
async def patch_lineage_edge(
    from_entity: str,
    from_id: str,
    to_entity: str,
    to_id: str,
    body: list = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """JSON Patch 编辑边细节（add/remove/replace/test），服务端覆写 updatedAt/updatedBy"""
    edge = await _run(
        lambda: lineage_service.patch_edge_details(
            session,
            from_collection=from_entity,
            from_ref=from_id,
            to_collection=to_entity,
            to_ref=to_id,
            operations=body,
        )
    )
    return {"edge": edge}


@router.patch(
    "/lineage/{from_entity}/name/{from_fqn}/{to_entity}/name/{to_fqn}",
    response_class=ORJSONResponse,
)
async def patch_lineage_edge_by_name(
    from_entity: str,
    from_fqn: str,
    to_entity: str,
    to_fqn: str,
    body: list = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """JSON Patch 编辑边细节（by-name 变体）"""
    edge = await _run(
        lambda: lineage_service.patch_edge_details(
            session,
            from_collection=from_entity,
            from_ref=from_fqn,
            to_collection=to_entity,
            to_ref=to_fqn,
            operations=body,
        )
    )
    return {"edge": edge}


@router.get("/lineage/getPlatformLineage", response_class=ORJSONResponse)
async def get_platform_lineage(
    session: AsyncSession = Depends(get_db_session),
    view: str = "all",
    include: str | None = None,
):
    """平台血缘：管道驱动边一跳总览（view=service|domain|dataProduct|all）"""
    return await _run(
        lambda: lineage_service.get_platform_lineage(
            session, view=view, include_deleted=include in ("deleted", "all")
        )
    )


@router.get("/lineage/getDataQualityLineage", response_class=ORJSONResponse)
async def get_data_quality_lineage(
    session: AsyncSession = Depends(get_db_session),
    fqn: str = Query(...),
    upstreamDepth: int = 3,
):
    """数据质量血缘：上游追溯 + 失败传播子图"""
    return await _run(
        lambda: lineage_service.get_data_quality_lineage(
            session, fqn=fqn, upstream_depth=upstreamDepth
        )
    )


@router.get("/lineage/export", response_class=PlainTextResponse)
async def export_lineage(
    session: AsyncSession = Depends(get_db_session),
    fqn: str = Query(...),
    upstreamDepth: int = 3,
    downstreamDepth: int = 3,
):
    """血缘导出（CSV）：可达子图边级 20 列"""
    csv_text = await _run(
        lambda: lineage_service.export_csv(
            session, fqn=fqn, upstream_depth=upstreamDepth, downstream_depth=downstreamDepth
        )
    )
    return PlainTextResponse(csv_text, media_type="text/csv; charset=utf-8")


@router.get("/lineage/exportAsync", response_class=PlainTextResponse)
async def export_lineage_async(
    session: AsyncSession = Depends(get_db_session),
    fqn: str = Query(...),
    upstreamDepth: int = 3,
    downstreamDepth: int = 3,
):
    """血缘异步导出：本部署同步等价执行（沿 C1 entity exportAsync 裁定）"""
    csv_text = await _run(
        lambda: lineage_service.export_csv(
            session, fqn=fqn, upstream_depth=upstreamDepth, downstream_depth=downstreamDepth
        )
    )
    return PlainTextResponse(csv_text, media_type="text/csv; charset=utf-8")


@router.get("/lineage/exportByEntityCountAsync", response_class=PlainTextResponse)
async def export_lineage_by_entity_count_async(
    session: AsyncSession = Depends(get_db_session),
    fqn: str = Query(...),
    direction: str = "Downstream",
    nodeDepth: int = 0,
    from_index: int = Query(0, alias="from"),
    size: int | None = Query(None),
):
    """定向层切片导出（同步等价）：nodeDepth 指定层、from/size 截断"""
    csv_text = await _run(
        lambda: lineage_service.export_csv_layer_slice(
            session,
            fqn=fqn,
            direction=direction,
            node_depth=nodeDepth,
            from_index=from_index,
            size=size,
        )
    )
    return PlainTextResponse(csv_text, media_type="text/csv; charset=utf-8")


def _collection_of(entity_type: str) -> str:
    """Alon 传 entityType（如 table）→ 集合路径（tables）；直传集合名兼容"""
    from framework.entity.registry import ENTITY_REGISTRY
    from ontology.registry import get_spec_by_collection

    spec = ENTITY_REGISTRY.get(entity_type)
    if spec is not None:
        return spec.collection_path
    return get_spec_by_collection(entity_type).collection_path


def _edge_om_form(edge: dict, type_by_id: dict[str, str]) -> dict:
    """自研扁平边 {fromId,toId,edgeJson} → OM EdgeDetails {fromEntity,toEntity,lineageDetails}

    前端 lineage-layout resolveEdges 按 OM 契约读 fromEntity/toEntity（与平台
    视图 get_platform_lineage 同形）；自研形态会让前端边解析抛错致图空。
    """
    return {
        "fromEntity": {
            "id": edge["fromId"],
            "type": type_by_id.get(edge["fromId"], "table"),
        },
        "toEntity": {
            "id": edge["toId"],
            "type": type_by_id.get(edge["toId"], "table"),
        },
        "lineageDetails": edge.get("edgeJson") or {},
    }


def _nodes_om_form(result: dict) -> dict:
    """节点数组 → OM nodes 字典 {fqn: {entity, nodeDepth}}（与平台视图同形）

    entity.paging.entityUpstreamCount/entityDownstreamCount 为前端节点
    「上游/下游」徽章数据源（OM 节点契约），缺省恒 0；此处按图内邻接边
    聚合计数（当前默认深度 1 时与 OM 全量语义一致，深层分页语义随
    getLineageByEntityCount 后续扩展）。
    """
    up_counts: dict[str, int] = {}
    down_counts: dict[str, int] = {}
    for edge in result["edges"]:
        down_counts[edge["fromId"]] = down_counts.get(edge["fromId"], 0) + 1
        up_counts[edge["toId"]] = up_counts.get(edge["toId"], 0) + 1

    nodes_map: dict[str, dict] = {}
    for node in result["nodes"]:
        summary = {k: v for k, v in node.items() if k != "level"}
        depth = node.get("level", 0)
        summary["nodeDepth"] = depth
        summary["paging"] = {
            "entityUpstreamCount": up_counts.get(summary["id"], 0),
            "entityDownstreamCount": down_counts.get(summary["id"], 0),
        }
        fqn = summary.get("fullyQualifiedName") or summary.get("name") or str(summary.get("id"))
        nodes_map[fqn] = {"entity": summary, "nodeDepth": depth}
    return nodes_map


def _split_edges_om(result: dict) -> tuple[list[dict], list[dict]]:
    """扁平 edges → OM upstreamEdges/downstreamEdges（按节点 BFS 层级判流向）

    上游边 = 流向 seed 且落点仍在非正层（如 -1→0）；跨侧/同层/回流归下游。
    """
    levels = {node["id"]: node.get("level", 0) for node in result["nodes"]}
    upstream: list[dict] = []
    downstream: list[dict] = []
    for edge in result["edges"]:
        from_level = levels.get(edge["fromId"], 0)
        to_level = levels.get(edge["toId"], 0)
        if to_level > from_level and to_level <= 0:
            upstream.append(edge)
        else:
            downstream.append(edge)
    return upstream, downstream


def _depth_info(result: dict, side: str) -> list[dict]:
    """按层计数（L2/L3 paginationInfo 形态：[{depth, entityCount}]）"""
    counts: dict[int, int] = {}
    for node in result["nodes"]:
        level = int(node.get("level", 0))
        if side == "upstream" and level >= 0:
            continue
        if side == "downstream" and level <= 0:
            continue
        counts[abs(level)] = counts.get(abs(level), 0) + 1
    return [
        {"depth": depth, "entityCount": count, "deleted": 0}
        for depth, count in sorted(counts.items())
    ]


@router.get("/lineage/getLineage", response_class=ORJSONResponse)
@router.get("/lineage/getLineage/{direction}", response_class=ORJSONResponse)
async def get_lineage_om_form(
    direction: str | None = None,
    session: AsyncSession = Depends(get_db_session),
    fqn: str = Query(...),
    type: str = Query(...),
    upstreamDepth: int = 1,
    downstreamDepth: int = 1,
    size: int | None = None,
    from_index: int = Query(0, alias="from"),
    includeDeleted: bool = False,
    query_filter: str | None = Query(None),
    column_filter: str | None = Query(None),
):
    """L1：OM GET /lineage/getLineage[/{direction}] 形态（Alon 前端主查询）

    type 为 entityType（table 等）；direction PascalCase（Upstream/Downstream）；
    响应 OM LineageData 形态 {nodes, upstreamEdges, downstreamEdges}——服务层
    扁平 edges 按 BFS 层级拆分；query_filter/column_filter 暂不生效（登记）。
    """
    direction_param = (direction or "both").lower()
    if direction_param not in ("both", "upstream", "downstream"):
        raise HTTPException(status_code=400, detail=f"未知方向: {direction}")
    result = await _run(
        lambda: lineage_service.get_lineage(
            session,
            collection=_collection_of(type),
            ref=fqn,
            direction=direction_param,
            depth=max(upstreamDepth, downstreamDepth),
            include_deleted=includeDeleted,
        )
    )
    upstream, downstream = _split_edges_om(result)
    type_by_id = {node["id"]: node.get("entityType", "table") for node in result["nodes"]}
    upstream = [_edge_om_form(edge, type_by_id) for edge in upstream]
    downstream = [_edge_om_form(edge, type_by_id) for edge in downstream]
    return {"nodes": _nodes_om_form(result), "upstreamEdges": upstream, "downstreamEdges": downstream}


@router.get("/lineage/getLineageByEntityCount", response_class=ORJSONResponse)
async def get_lineage_by_entity_count(
    session: AsyncSession = Depends(get_db_session),
    direction: str = "Downstream",
    entityType: str = Query(...),
    fqn: str = Query(...),
    from_index: int = Query(0, alias="from"),
    maxDepth: int = 3,
    size: int | None = None,
    upstreamDepth: int = 1,
    downstreamDepth: int = 1,
    include_pagination_info: bool = True,
):
    """L2：定向层分页血缘（影响分析表消费）：nodes 带 nodeDepth + paginationInfo

    from/size 对按 |nodeDepth| 排序的节点切片；query_filter 暂不生效（登记）。
    """
    direction_param = direction.lower()
    if direction_param not in ("upstream", "downstream"):
        direction_param = "downstream"
    result = await _run(
        lambda: lineage_service.get_lineage(
            session,
            collection=_collection_of(entityType),
            ref=fqn,
            direction=direction_param,
            depth=max(maxDepth, upstreamDepth if direction_param == "upstream" else downstreamDepth),
            include_deleted=False,
        )
    )
    ordered = sorted(result["nodes"], key=lambda n: (abs(int(n.get("level", 0))), str(n.get("fullyQualifiedName", ""))))
    end = from_index + size if size else None
    nodes = [
        {**{k: v for k, v in node.items() if k != "level"}, "nodeDepth": node.get("level", 0)}
        for node in ordered[from_index:end]
    ]
    payload: dict = {"nodes": nodes}
    if include_pagination_info:
        payload["paginationInfo"] = {
            "upstreamDepthInfo": _depth_info(result, "upstream"),
            "downstreamDepthInfo": _depth_info(result, "downstream"),
        }
    return payload


@router.get("/lineage/getPaginationInfo", response_class=ORJSONResponse)
async def get_pagination_info(
    session: AsyncSession = Depends(get_db_session),
    entityType: str = Query(...),
    fqn: str = Query(...),
    upstreamDepth: int = 3,
    downstreamDepth: int = 3,
):
    """L3：上下游分页信息（层级计数）"""
    result = await _run(
        lambda: lineage_service.get_lineage(
            session,
            collection=_collection_of(entityType),
            ref=fqn,
            direction="both",
            depth=max(upstreamDepth, downstreamDepth),
            include_deleted=False,
        )
    )
    return {
        "upstreamDepthInfo": _depth_info(result, "upstream"),
        "downstreamDepthInfo": _depth_info(result, "downstream"),
    }


@router.get("/lineage/fkCandidates", response_class=ORJSONResponse)
async def list_lineage_fk_candidates(
    service: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:lineage:read")),
):
    """FK→血缘候选列表（实时派生零持久化）：new/linked/invalid 三态分类"""
    return await _run(lambda: fk_candidate_service.list_candidates(session, service))


@router.post("/lineage/fkCandidates/confirm", response_class=ORJSONResponse)
async def confirm_lineage_fk_candidates(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:lineage:write")),
):
    """批量确认候选入库：服务端按 fqn 对重派生列对，逐条幂等（created/merged/error）"""
    return await _run(lambda: fk_candidate_service.confirm_candidates(session, body.get("candidates")))


@router.delete("/lineage/fkCandidates", response_class=ORJSONResponse)
async def remove_lineage_fk_edges(
    service: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:lineage:write")),
):
    """清理 FK 派生边（仅 edge_json.fkConstraint 标注边），service 可选过滤 from 端前缀"""
    return await _run(lambda: fk_candidate_service.remove_fk_edges(session, service))


@router.get("/lineage/{collection}/{ref}", response_class=ORJSONResponse)
async def get_lineage(
    collection: str,
    ref: str,
    session: AsyncSession = Depends(get_db_session),
    direction: str = "both",
    depth: int = 3,
    include: str | None = None,
):
    """血缘图查询：direction=both/upstream/downstream；深度超限按上限截断并标记"""
    from fastapi import Query

    result = await _run(
        lambda: lineage_service.get_lineage(
            session,
            collection=collection,
            ref=ref,
            direction=direction,
            depth=depth,
            include_deleted=include in ("deleted", "all"),
        )
    )
    return result
