"""血缘服务（edge 表 relation='lineage'，列级细节在 edge_json.columnsLineage）"""

from sqlalchemy import and_, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.ctx import get_user_id
from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.common.json_patch import apply_json_patch
from ontology.common.jsonb_utils import jsonb_extract_text
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.entity.entity_repository import EntityRepository

LINEAGE_RELATION = "lineage"

# OM LineageDetails.source 枚举（11 值）
LINEAGE_SOURCES = (
    "Manual",
    "ViewLineage",
    "QueryLineage",
    "PipelineLineage",
    "DashboardLineage",
    "DbtLineage",
    "SparkLineage",
    "OpenLineage",
    "ExternalTableLineage",
    "CrossDatabaseLineage",
    "ChildAssets",
)
DEFAULT_LINEAGE_SOURCE = "Manual"


def _spec_for(key: str):
    """实体类型/集合路径 → spec：registry 优先，回落资产域 v1 分表/v2 共享单表/服务域

    血缘端点入参两口径并存（OM entityType "table" 与 REST 路径段 "tables"）；
    registry 只登记治理域实体，资产域（table/databaseSchema/...）与服务域
    （databaseService/...）走独立 specs——血缘读写必须能解析到资产与服务
    实体，统一在此归一。
    """
    from framework.entity.registry import ENTITY_REGISTRY, iter_entity_specs
    from ontology.entities import ASSET_SPECS, ASSET_V2_SPECS
    from ontology.registry import _COLLECTION_INDEX

    spec = (
        ENTITY_REGISTRY.get(key)
        or ASSET_SPECS.get(key)
        or ASSET_V2_SPECS.get(key)
        or next(
            (s for s in iter_entity_specs(owner="meta") if s.entity_type == key),
            None,
        )
    )
    if spec is not None:
        return spec
    entity_type = _COLLECTION_INDEX.get(key)
    if entity_type is not None:
        return ENTITY_REGISTRY.get(entity_type)
    for candidate in iter_entity_specs():
        if candidate.collection_path == key:
            return candidate
    return None

# 血缘导出固定 20 列（对齐 OM 异步导出语义）
EXPORT_CSV_HEADERS = (
    "fromEntityFQN",
    "fromServiceName",
    "fromServiceType",
    "fromOwners",
    "fromDomain",
    "toEntityFQN",
    "toServiceName",
    "toServiceType",
    "toOwners",
    "toDomain",
    "fromChildEntityFQN",
    "toChildEntityFQN",
    "pipelineName",
    "pipelineDisplayName",
    "pipelineType",
    "pipelineDescription",
    "pipelineOwners",
    "pipelineDomain",
    "pipelineServiceName",
    "pipelineServiceType",
)

# LineageDetails 顶层键（PATCH 写回 edge_json 的白名单）
LINEAGE_DETAIL_KEYS = (
    "description",
    "sqlQuery",
    "columnsLineage",
    "pipeline",
    "source",
    "assetEdges",
    "fkConstraint",
    "createdAt",
    "createdBy",
    "updatedAt",
    "updatedBy",
)


def _now_millis() -> int:
    from datetime import UTC, datetime

    return int(datetime.now(UTC).timestamp() * 1000)


def _rows_to_csv(rows: list[list[str]]) -> str:
    """行集 → CSV 文本（首行固定 20 列表头）"""
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(EXPORT_CSV_HEADERS)
    writer.writerows(rows)
    return buffer.getvalue()

# 深度上限（4.2 图查询用）：防止无界递归
MAX_LINEAGE_DEPTH = 5

# hydrate 单次批量上限
MAX_HYDRATE_ENTITIES = 200


def _columns_to_columns_lineage(columns: list[dict] | None) -> list[dict]:
    """旧 columns（{fromColumn,toColumn}）→ OM columnsLineage 形状"""
    lineage = []
    for item in columns or []:
        if not isinstance(item, dict):
            continue
        from_column = item.get("fromColumn")
        to_column = item.get("toColumn")
        if from_column and to_column:
            lineage.append({"fromColumns": [from_column], "toColumn": to_column})
    return lineage


def normalize_edge_details(edge_json: dict) -> dict:
    """edge_json → LineageDetails 视图（旧 columns 键归一化，OM 契约形状）

    读兼容：存量边仅含旧 columns 键时归一化为 columnsLineage；source 缺省 Manual。
    """
    details: dict = {}
    if edge_json.get("description"):
        details["description"] = edge_json["description"]
    if edge_json.get("sqlQuery"):
        details["sqlQuery"] = edge_json["sqlQuery"]
    columns_lineage = edge_json.get("columnsLineage") or _columns_to_columns_lineage(
        edge_json.get("columns")
    )
    if columns_lineage:
        details["columnsLineage"] = columns_lineage
    if edge_json.get("pipeline"):
        details["pipeline"] = edge_json["pipeline"]
    details["source"] = edge_json.get("source") or DEFAULT_LINEAGE_SOURCE
    if edge_json.get("fkConstraint"):
        details["fkConstraint"] = edge_json["fkConstraint"]
    for key in ("assetEdges", "createdAt", "createdBy", "updatedAt", "updatedBy"):
        if edge_json.get(key) is not None:
            details[key] = edge_json[key]
    return details


class LineageService:
    """血缘边管理：添加（幂等 upsert）/删除/直连查询"""

    async def add_edge(
        self,
        session: AsyncSession,
        *,
        from_collection: str,
        from_ref: str,
        to_collection: str,
        to_ref: str,
        description: str | None = None,
        columns: list[dict] | None = None,
        columns_lineage: list[dict] | None = None,
        sql_query: str | None = None,
        pipeline: dict | str | None = None,
        source: str | None = None,
        fk_constraint: dict | None = None,
    ) -> EntityRelationEdge:
        """添加血缘边；from/to 实体必须存在且属于当前租户（跨租户 404 语义）

        幂等：同 (from, to) 已存在时合并更新细节而非重复建边（未传字段保留原值）。
        fk_constraint：FK→血缘派生标注（{"constraintColumns","referredColumns","derivedAt","derivedBy"}），
        仅由 fk_candidate_service 写入，承载来源身份供清理端点定向删除。
        """
        if source is not None and source not in LINEAGE_SOURCES:
            raise EntityValidationError(f"非法血缘来源 source: {source}")

        from_entity = await self._resolve(session, from_collection, from_ref)
        to_entity = await self._resolve(session, to_collection, to_ref)

        if from_entity.id == to_entity.id:
            raise EntityConflictError("禁止建立自环血缘边")

        pipeline_ref = await self._resolve_pipeline_ref(session, pipeline) if pipeline else None
        columns_effective = columns_lineage or _columns_to_columns_lineage(columns)

        edge_json: dict = {}
        if source is not None:
            edge_json["source"] = source
        if description:
            edge_json["description"] = description
        if sql_query:
            edge_json["sqlQuery"] = sql_query
        if columns_effective:
            edge_json["columnsLineage"] = columns_effective
        if pipeline_ref:
            edge_json["pipeline"] = pipeline_ref
        if fk_constraint:
            edge_json["fkConstraint"] = fk_constraint

        existing = await self._find_edge(session, from_entity.id, to_entity.id)
        if existing is not None:
            existing.edge_json = {**existing.edge_json, **edge_json}
            existing.edge_json["updatedAt"] = _now_millis()
            updated_by = get_user_id()
            if updated_by:
                existing.edge_json["updatedBy"] = updated_by
            await session.flush([existing])
            return existing

        edge_json.setdefault("source", DEFAULT_LINEAGE_SOURCE)
        edge_json["createdAt"] = _now_millis()
        created_by = get_user_id()
        if created_by:
            edge_json["createdBy"] = created_by
        edge = EntityRelationEdge(
            from_id=from_entity.id,
            to_id=to_entity.id,
            from_entity=self._entity_type(from_collection),
            to_entity=self._entity_type(to_collection),
            relation=LINEAGE_RELATION,
            edge_json=edge_json,
            tenant_id=TenantContext.get_tenant_id(),
        )
        session.add(edge)
        await session.flush([edge])
        return edge

    async def _resolve_pipeline_ref(self, session: AsyncSession, pipeline: dict | str) -> dict:
        """pipeline 引用（{id|fullyQualifiedName} 或 fqn/id 字符串）→ 存储引用摘要

        双域解析：两域键名撞 'pipeline'（OM LineageDetails.pipeline 的
        EntityReference type 恒为 "pipeline"）——vendor 管线连接器
        （dagster/airflow 等）写边引用 data-pipeline 资产（om_asset_entity），
        管线归因边与 PATCH 重校验引用 ingestionPipeline 实体
        （ingestion_pipeline_entity）。摄取管线优先回查、miss 落资产域，
        两表 id 均为 UUID4 生成无撞实体可能。实体不存在/跨租户按 404 语义。
        """
        from framework.entity.registry import get_entity_spec
        from ontology.entities import ASSET_V2_SPECS

        if isinstance(pipeline, str):
            ref: dict = {"fullyQualifiedName": pipeline} if "." in pipeline else {"id": pipeline}
        else:
            ref = pipeline
        entity = None
        for spec in (get_entity_spec("ingestionPipeline"), ASSET_V2_SPECS["pipeline"]):
            repository = EntityRepository(spec)
            if ref.get("id"):
                entity = await repository.get_by_id(session, str(ref["id"]))
            if entity is None and ref.get("fullyQualifiedName"):
                entity = await repository.get_by_fqn(session, str(ref["fullyQualifiedName"]))
            if entity is not None:
                break
        if entity is None:
            raise EntityNotFoundError(f"pipeline 不存在: {pipeline}")
        return {
            "id": str(entity.id),
            "type": "pipeline",
            "name": entity.name,
            "fullyQualifiedName": entity.fully_qualified_name,
        }

    async def remove_edge(
        self,
        session: AsyncSession,
        *,
        from_collection: str,
        from_ref: str,
        to_collection: str,
        to_ref: str,
    ) -> None:
        from_entity = await self._resolve(session, from_collection, from_ref)
        to_entity = await self._resolve(session, to_collection, to_ref)
        query = delete(EntityRelationEdge).where(
            EntityRelationEdge.relation == LINEAGE_RELATION,
            EntityRelationEdge.from_id == from_entity.id,
            EntityRelationEdge.to_id == to_entity.id,
        )
        await session.execute(query)

    async def get_edge_details_by_ids(self, session: AsyncSession, *, from_id: str, to_id: str) -> dict:
        """边细节读取（by-id）：返回 LineageDetails 视图，边不存在 404"""
        edge = await self._find_edge(session, from_id, to_id)
        if edge is None:
            raise EntityNotFoundError(f"血缘边不存在: {from_id} -> {to_id}")
        return normalize_edge_details(edge.edge_json)

    async def get_edge_details(
        self,
        session: AsyncSession,
        *,
        from_collection: str,
        from_ref: str,
        to_collection: str,
        to_ref: str,
    ) -> dict:
        """边细节读取（by-name/id，实体解析 404 语义）"""
        from_entity = await self._resolve(session, from_collection, from_ref)
        to_entity = await self._resolve(session, to_collection, to_ref)
        return await self.get_edge_details_by_ids(
            session, from_id=from_entity.id, to_id=to_entity.id
        )

    async def patch_edge_details(
        self,
        session: AsyncSession,
        *,
        from_collection: str,
        from_ref: str,
        to_collection: str,
        to_ref: str,
        operations: list[dict],
    ) -> dict:
        """JSON Patch 编辑边细节：原子应用 + 校验链 + 服务端审计覆写，返回更新后视图

        校验链：columnsLineage 列归属（无效项过滤）→ pipeline 引用存在性（无效 400）
        → source 枚举（非法 400）；不支持 op 由 apply_json_patch 抛 JsonPatchError（400）。
        """
        from_entity = await self._resolve(session, from_collection, from_ref)
        to_entity = await self._resolve(session, to_collection, to_ref)
        edge = await self._find_edge(session, from_entity.id, to_entity.id)
        if edge is None:
            raise EntityNotFoundError(f"血缘边不存在: {from_entity.id} -> {to_entity.id}")

        current = normalize_edge_details(edge.edge_json)
        patched = apply_json_patch(current, operations)
        patched = await self._validate_patched_details(
            session, from_entity, to_entity, patched
        )

        new_json = {
            key: value for key, value in edge.edge_json.items() if key not in LINEAGE_DETAIL_KEYS
        }
        for key in LINEAGE_DETAIL_KEYS:
            if key in patched:
                new_json[key] = patched[key]
        new_json["updatedAt"] = _now_millis()
        updated_by = get_user_id()
        if updated_by:
            new_json["updatedBy"] = updated_by
        edge.edge_json = new_json
        await session.flush([edge])
        return normalize_edge_details(edge.edge_json)

    async def _validate_patched_details(
        self, session: AsyncSession, from_entity, to_entity, patched: dict
    ) -> dict:
        if "columnsLineage" in patched and patched["columnsLineage"] is not None:
            patched["columnsLineage"] = self._filter_valid_columns_lineage(
                from_entity, to_entity, patched["columnsLineage"]
            )
        if patched.get("pipeline"):
            try:
                patched["pipeline"] = await self._resolve_pipeline_ref(
                    session, patched["pipeline"]
                )
            except EntityNotFoundError as exc:
                raise EntityValidationError(f"pipeline 引用不存在: {patched['pipeline']}") from exc
        source = patched.get("source")
        if source is not None and source not in LINEAGE_SOURCES:
            raise EntityValidationError(f"非法血缘来源 source: {source}")
        return patched

    @staticmethod
    def _filter_valid_columns_lineage(from_entity, to_entity, items) -> list[dict]:
        """列归属过滤：两端实体 payload.columns 非空时严格校验，否则跳过（无效项剔除）"""
        if not isinstance(items, list):
            raise EntityValidationError("columnsLineage 必须为数组")
        from_columns = LineageService._column_names(from_entity)
        to_columns = LineageService._column_names(to_entity)
        valid: list[dict] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("toColumn"):
                continue
            from_refs = item.get("fromColumns")
            if not isinstance(from_refs, list) or not from_refs:
                continue
            if from_columns is not None and not set(from_refs) <= from_columns:
                continue
            if to_columns is not None and item["toColumn"] not in to_columns:
                continue
            valid.append(item)
        return valid

    @staticmethod
    def _column_names(entity) -> set[str] | None:
        columns = (getattr(entity, "payload", None) or {}).get("columns")
        if not isinstance(columns, list) or not columns:
            return None
        names = {
            column["name"] for column in columns if isinstance(column, dict) and column.get("name")
        }
        return names or None

    async def direct_edges(self, session: AsyncSession, entity_id: str) -> list[EntityRelationEdge]:
        """直连边查询（图遍历见 4.2 递归实现）"""
        from sqlalchemy import or_

        query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == LINEAGE_RELATION,
            or_(
                EntityRelationEdge.from_id == entity_id,
                EntityRelationEdge.to_id == entity_id,
            ),
        )
        result = await session.execute(query)
        return list(result.scalars().all())


    async def _walk(
        self, session: AsyncSession, seed_id: str, direction: str, max_depth: int
    ) -> dict[str, int]:
        """递归 CTE 遍历：返回 {node_id: 最浅层级}（SQL 内显式租户过滤）"""
        from sqlalchemy import text

        join_on = "e.from_id = w.node_id" if direction != "upstream" else "e.to_id = w.node_id"
        next_col = "e.to_id" if direction != "upstream" else "e.from_id"
        sql = text(
            f"""
            WITH RECURSIVE walk(node_id, depth) AS (
                SELECT CAST(:seed AS varchar), 0
                UNION
                SELECT {next_col}, w.depth + 1
                FROM ontology.entity_relation e
                JOIN walk w ON {join_on}
                WHERE e.relation = 'lineage'
                  AND e.tenant_id = :tenant
                  AND w.depth < :depth
            )
            SELECT node_id, MIN(depth) AS depth FROM walk GROUP BY node_id
            """
        )
        result = await session.execute(
            sql,
            {
                "seed": seed_id,
                "tenant": TenantContext.get_tenant_id(),
                "depth": max_depth,
            },
        )
        return {row.node_id: int(row.depth) for row in result}

    async def get_lineage(
        self,
        session: AsyncSession,
        *,
        collection: str,
        ref: str,
        direction: str = "both",
        depth: int = 3,
        include_deleted: bool = False,
    ) -> dict:
        """血缘图查询：递归 CTE + 方向 + 深度上限截断标记 + 软删节点标记"""
        if direction not in ("both", "upstream", "downstream"):
            raise EntityNotFoundError(f"未知方向: {direction}")

        seed = await self._resolve(session, collection, ref)
        requested = depth
        truncated = requested > MAX_LINEAGE_DEPTH
        effective = min(requested, MAX_LINEAGE_DEPTH)

        reached: dict[str, int] = {seed.id: 0}
        if direction in ("both", "downstream"):
            for node_id, level in (await self._walk(session, seed.id, "downstream", effective)).items():
                if node_id not in reached or level < reached[node_id]:
                    reached[node_id] = level
        if direction in ("both", "upstream"):
            for node_id, level in (await self._walk(session, seed.id, "upstream", effective)).items():
                if node_id not in reached or level < reached[node_id]:
                    reached[node_id] = level

        # 落在可达集内的血缘边
        edge_query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == LINEAGE_RELATION,
            EntityRelationEdge.from_id.in_(list(reached)),
            EntityRelationEdge.to_id.in_(list(reached)),
        )
        edges = list((await session.execute(edge_query)).scalars().all())

        # 节点摘要（含类型/名称/FQN/删除态）
        type_by_id = {edge.from_id: edge.from_entity for edge in edges}
        type_by_id.update({edge.to_id: edge.to_entity for edge in edges})
        type_by_id[seed.id] = self._entity_type(collection)

        nodes = await self._load_nodes(session, reached, type_by_id)
        if not include_deleted:
            alive = {node["id"] for node in nodes if not node["deleted"]}
            nodes = [node for node in nodes if not node["deleted"]]
            edges = [edge for edge in edges if edge.from_id in alive and edge.to_id in alive]

        return {
            "nodes": nodes,
            "edges": [
                {
                    "fromId": edge.from_id,
                    "toId": edge.to_id,
                    "edgeJson": normalize_edge_details(edge.edge_json),
                }
                for edge in edges
            ],
            "truncated": truncated,
            "maxDepth": MAX_LINEAGE_DEPTH,
        }

    async def _load_nodes(
        self, session: AsyncSession, reached: dict[str, int], type_by_id: dict[str, str]
    ) -> list[dict]:
        ids_by_type: dict[str, list[str]] = {}
        for node_id in reached:
            entity_type = type_by_id.get(node_id)
            if entity_type:
                ids_by_type.setdefault(entity_type, []).append(node_id)

        nodes: list[dict] = []
        for entity_type, ids in ids_by_type.items():
            spec = _spec_for(entity_type)
            if spec is None:
                continue
            repository = EntityRepository(spec)
            for node_id in ids:
                entity = await repository.get_by_id(session, node_id, include_deleted=True)
                if entity is not None:
                    nodes.append(
                        {
                            "id": entity.id,
                            "entityType": entity_type,
                            "name": entity.name,
                            "fullyQualifiedName": entity.fully_qualified_name,
                            "deleted": entity.deleted,
                            "level": reached[node_id],
                        }
                    )
        nodes.sort(key=lambda item: (item["level"], item["fullyQualifiedName"]))
        return nodes

    async def _load_entity_map(self, session: AsyncSession, refs: list[tuple[str, str]]) -> dict:
        """按 (entity_type, id) 载入实体 Map（含软删，调用方自行过滤）"""
        ids_by_type: dict[str, set[str]] = {}
        for entity_type, entity_id in refs:
            ids_by_type.setdefault(entity_type, set()).add(entity_id)

        entities: dict = {}
        for entity_type, ids in ids_by_type.items():
            spec = _spec_for(entity_type)
            if spec is None:
                continue
            repository = EntityRepository(spec)
            for entity_id in ids:
                entity = await repository.get_by_id(session, entity_id, include_deleted=True)
                if entity is not None:
                    entities[entity.id] = (entity, entity_type)
        return entities

    @staticmethod
    def _entity_summary(entity, entity_type: str) -> dict:
        payload = getattr(entity, "payload", None) or {}
        fqn = entity.fully_qualified_name or ""
        service = fqn.split(".", 1)[0] if "." in fqn else None
        return {
            "id": str(entity.id),
            "type": entity_type,
            "name": entity.name,
            "fullyQualifiedName": fqn,
            "service": {"name": service} if service else None,
            "domain": payload.get("domain"),
        }

    async def get_platform_lineage(
        self, session: AsyncSession, *, view: str = "all", include_deleted: bool = False
    ) -> dict:
        """平台血缘：管道驱动边一跳总览（SearchLineageResult 同构 Map 键控）

        view=service 聚合服务信息（边仍逐条）、domain 要求两端实体携带 domain、
        dataProduct 仅保留两端均被数据产品端口（portOf 边）收录的边。
        """
        if view not in ("all", "service", "domain", "dataProduct"):
            raise EntityValidationError(f"非法视图 view: {view}")

        query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == LINEAGE_RELATION,
            jsonb_extract_text(EntityRelationEdge.edge_json, "pipeline").is_not(None),
        )
        edges = list((await session.execute(query)).scalars().all())
        if not edges:
            return {"nodes": {}, "upstreamEdges": {}}

        entities = await self._load_entity_map(
            session, [(edge.from_entity, edge.from_id) for edge in edges]
            + [(edge.to_entity, edge.to_id) for edge in edges]
        )

        if view == "dataProduct":
            from ontology.services.entity.entity_edge_service import RELATION_PORT

            port_query = (
                select(EntityRelationEdge.from_id)
                .where(EntityRelationEdge.relation == RELATION_PORT)
                .distinct()
            )
            port_ids = set((await session.execute(port_query)).scalars().all())

        nodes_map: dict[str, dict] = {}
        edges_map: dict[str, dict] = {}
        for edge in edges:
            from_ref = entities.get(edge.from_id)
            to_ref = entities.get(edge.to_id)
            if from_ref is None or to_ref is None:
                continue
            from_entity, _ = from_ref
            to_entity, _ = to_ref
            if not include_deleted and (from_entity.deleted or to_entity.deleted):
                continue
            if view == "domain" and not (
                (from_entity.payload or {}).get("domain")
                and (to_entity.payload or {}).get("domain")
            ):
                continue
            if view == "dataProduct" and not (
                str(from_entity.id) in port_ids and str(to_entity.id) in port_ids
            ):
                continue
            from_summary = self._entity_summary(from_entity, edge.from_entity)
            to_summary = self._entity_summary(to_entity, edge.to_entity)
            for summary in (from_summary, to_summary):
                nodes_map.setdefault(summary["fullyQualifiedName"], {"entity": summary, "nodeDepth": 0})
            doc_id = f"{edge.from_id}--->{edge.to_id}"
            edges_map[doc_id] = {
                "fromEntity": from_summary,
                "toEntity": to_summary,
                **normalize_edge_details(edge.edge_json),
            }
        return {"nodes": nodes_map, "upstreamEdges": edges_map}

    async def get_data_quality_lineage(
        self, session: AsyncSession, *, fqn: str, upstream_depth: int = 3
    ) -> dict:
        """数据质量血缘：上游 CTE 可达集 + 用例失败判定 + 失败传播子图

        失败判定： testCase（payload.entityLink 指向节点）最近一次结果 status=Failed；
        子图 = 失败节点沿下游方向回溯至根表（seed）途经的全部节点与边。
        """
        from ontology.entities import TEST_CASE_SPEC
        from ontology.models.quality import OmTestCaseResult

        seed = await self._resolve(session, "tables", fqn)
        effective = min(upstream_depth, MAX_LINEAGE_DEPTH)
        reached = await self._walk(session, seed.id, "upstream", effective)
        reached[seed.id] = 0

        edge_query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == LINEAGE_RELATION,
            EntityRelationEdge.from_id.in_(list(reached)),
            EntityRelationEdge.to_id.in_(list(reached)),
        )
        edges = list((await session.execute(edge_query)).scalars().all())

        type_by_id = {edge.from_id: edge.from_entity for edge in edges}
        type_by_id.update({edge.to_id: edge.to_entity for edge in edges})
        type_by_id[seed.id] = self._entity_type("tables")
        nodes = await self._load_nodes(session, reached, type_by_id)
        alive = {node["id"] for node in nodes if not node["deleted"]}
        nodes = [node for node in nodes if not node["deleted"]]
        edges = [edge for edge in edges if edge.from_id in alive and edge.to_id in alive]

        # 失败判定：节点 entityLink → testCase → 最近一次结果
        links_by_node: dict[str, str] = {}
        for node in nodes:
            links_by_node[f"<#E::{node['entityType']}::{node['fullyQualifiedName']}>"] = node["id"]
        failed_node_ids: set[str] = set()
        if links_by_node:
            case_spec = TEST_CASE_SPEC
            case_query = select(case_spec.model).where(
                jsonb_extract_text(case_spec.model.payload, "entityLink").in_(list(links_by_node))
            )
            case_rows = list((await session.execute(case_query)).scalars().all())
            node_by_case_fqn = {
                case.fully_qualified_name: links_by_node[(case.payload or {}).get("entityLink")]
                for case in case_rows
                if (case.payload or {}).get("entityLink") in links_by_node
            }
            if node_by_case_fqn:
                result_query = (
                    select(OmTestCaseResult)
                    .where(OmTestCaseResult.case_fqn.in_(list(node_by_case_fqn)))
                    .order_by(OmTestCaseResult.timestamp.desc())
                )
                result_rows = list((await session.execute(result_query)).scalars().all())
                latest_status: dict[str, str] = {}
                for row in result_rows:
                    latest_status.setdefault(row.case_fqn, row.status)
                failed_node_ids = {
                    node_by_case_fqn[case_fqn]
                    for case_fqn, status in latest_status.items()
                    if status == "Failed"
                }

        # 失败传播子图：失败节点沿下游方向闭包（至根表），闭包内节点与边
        downstream: dict[str, list[str]] = {}
        for edge in edges:
            downstream.setdefault(edge.from_id, []).append(edge.to_id)
        closure = set(failed_node_ids)
        stack = list(failed_node_ids)
        while stack:
            current = stack.pop()
            for next_id in downstream.get(current, ()):
                if next_id not in closure and next_id in alive:
                    closure.add(next_id)
                    stack.append(next_id)

        sub_nodes = [
            {**node, "failed": node["id"] in failed_node_ids}
            for node in nodes
            if node["id"] in closure
        ]
        sub_edges = [
            {
                "fromId": edge.from_id,
                "toId": edge.to_id,
                "edgeJson": normalize_edge_details(edge.edge_json),
            }
            for edge in edges
            if edge.from_id in closure and edge.to_id in closure
        ]
        return {
            "nodes": sub_nodes,
            "edges": sub_edges,
            "nodesWithFailures": [
                node["fullyQualifiedName"] for node in sub_nodes if node["failed"]
            ],
        }

    async def export_csv(
        self,
        session: AsyncSession,
        *,
        fqn: str,
        upstream_depth: int = 3,
        downstream_depth: int = 3,
    ) -> str:
        """血缘导出：种子实体可达子图的边级 CSV（20 列固定表头）"""
        rows = await self._subgraph_export_rows(
            session,
            fqn=fqn,
            upstream_depth=upstream_depth,
            downstream_depth=downstream_depth,
        )
        return _rows_to_csv(rows)

    async def export_csv_layer_slice(
        self,
        session: AsyncSession,
        *,
        fqn: str,
        direction: str,
        node_depth: int,
        from_index: int = 0,
        size: int | None = None,
    ) -> str:
        """定向层切片导出（exportByEntityCountAsync 同步等价）

        等价裁定：nodeDepth 必填（负=上游层、正=下游层、0=根层），导出该层
        节点关联的边；from/size 作用于该层边集截断。
        """
        if direction not in ("Upstream", "Downstream"):
            raise EntityValidationError(f"非法方向 direction: {direction}（Upstream|Downstream）")
        seed = await self._resolve(session, "tables", fqn)
        level = abs(node_depth)
        if level == 0:
            layer_ids: set[str] = {seed.id}
        else:
            walk_direction = "upstream" if direction == "Upstream" else "downstream"
            reached = await self._walk(
                session, seed.id, walk_direction, min(level, MAX_LINEAGE_DEPTH)
            )
            layer_ids = {node_id for node_id, lv in reached.items() if lv == level}
        # 可达球扩一层：保证层节点的邻居（边端点）进入可达集供边/软删过滤
        rows = await self._subgraph_export_rows(
            session,
            fqn=fqn,
            upstream_depth=min(level + 1, MAX_LINEAGE_DEPTH),
            downstream_depth=min(level + 1, MAX_LINEAGE_DEPTH),
            layer_ids=layer_ids,
        )
        window = rows[from_index:] if from_index else rows
        if size is not None:
            window = window[:size]
        return _rows_to_csv(window)

    async def _subgraph_export_rows(
        self,
        session: AsyncSession,
        *,
        fqn: str,
        upstream_depth: int,
        downstream_depth: int,
        layer_ids: set[str] | None = None,
    ) -> list[list[str]]:
        """可达子图边行组装：20 列、软删剔除、按端点 FQN 排序、可选层过滤"""
        seed = await self._resolve(session, "tables", fqn)
        reached: dict[str, int] = {seed.id: 0}
        if upstream_depth > 0:
            for node_id, level in (
                await self._walk(session, seed.id, "upstream", min(upstream_depth, MAX_LINEAGE_DEPTH))
            ).items():
                reached[node_id] = min(reached.get(node_id, level), level)
        if downstream_depth > 0:
            for node_id, level in (
                await self._walk(session, seed.id, "downstream", min(downstream_depth, MAX_LINEAGE_DEPTH))
            ).items():
                reached[node_id] = min(reached.get(node_id, level), level)

        edge_query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == LINEAGE_RELATION,
            EntityRelationEdge.from_id.in_(list(reached)),
            EntityRelationEdge.to_id.in_(list(reached)),
        )
        edges = list((await session.execute(edge_query)).scalars().all())

        type_by_id = {edge.from_id: edge.from_entity for edge in edges}
        type_by_id.update({edge.to_id: edge.to_entity for edge in edges})
        type_by_id.setdefault(seed.id, "table")
        nodes = await self._load_nodes(session, reached, type_by_id)
        alive = {node["id"] for node in nodes if not node["deleted"]}
        edges = [edge for edge in edges if edge.from_id in alive and edge.to_id in alive]
        if layer_ids is not None:
            edges = [
                edge for edge in edges if edge.from_id in layer_ids or edge.to_id in layer_ids
            ]

        entities = await self._load_entity_map(
            session, [(edge.from_entity, edge.from_id) for edge in edges]
            + [(edge.to_entity, edge.to_id) for edge in edges]
        )
        rows = [self._export_row(edge, entities) for edge in edges]
        rows.sort(key=lambda row: (row[0], row[5]))
        return rows

    def _export_row(self, edge: EntityRelationEdge, entities: dict) -> list[str]:
        """单边 → 20 列行（本项目无对应信息的列留空，pipeline 引用尽力回填）"""
        from_entity, _ = entities.get(edge.from_id, (None, None))
        to_entity, _ = entities.get(edge.to_id, (None, None))
        details = edge.edge_json or {}
        pipeline = details.get("pipeline") or {}

        def _service_name(entity) -> str:
            fqn = getattr(entity, "fully_qualified_name", None) or ""
            return fqn.split(".", 1)[0] if "." in fqn else ""

        def _domain(entity) -> str:
            domain = (getattr(entity, "payload", None) or {}).get("domain") or {}
            return domain.get("fullyQualifiedName") or ""

        pipeline_fqn = pipeline.get("fullyQualifiedName") or ""
        return [
            (from_entity.fully_qualified_name if from_entity else "") or "",
            _service_name(from_entity),
            "",
            "",
            _domain(from_entity),
            (to_entity.fully_qualified_name if to_entity else "") or "",
            _service_name(to_entity),
            "",
            "",
            _domain(to_entity),
            "",
            "",
            pipeline_fqn or pipeline.get("name") or "",
            pipeline.get("name") or "",
            pipeline.get("type") or "",
            "",
            "",
            "",
            pipeline_fqn.split(".", 1)[0] if "." in pipeline_fqn else "",
            "",
        ]

    async def hydrate_entities(
        self,
        session: AsyncSession,
        *,
        entities: list[dict],
        fields: list[str] | None = None,
        include_deleted: bool = False,
    ) -> dict:
        """血缘实体批量详情：按类型分组逐 id 读取（上限 200），不存在/跨租户静默丢弃

        实体序列化与单体 GET 同构（entity_to_om_dict，fields 裁剪语义一致）。
        """
        from ontology.services.entity.entity_serializer import entity_to_om_dict

        if not isinstance(entities, list) or not entities:
            raise EntityValidationError("entities 不能为空")
        if len(entities) > MAX_HYDRATE_ENTITIES:
            raise EntityValidationError(f"entities 数量超出上限 {MAX_HYDRATE_ENTITIES}")

        parsed: list[tuple[str, str]] = []
        for item in entities:
            if not isinstance(item, dict) or not item.get("type") or not item.get("id"):
                raise EntityValidationError("entities 元素需包含 type 与 id")
            parsed.append((str(item["type"]), str(item["id"])))

        fields_set = set(fields or [])
        entities_by_type: dict[str, list[dict]] = {}
        dropped = 0
        for entity_type, entity_id in parsed:
            spec = _spec_for(entity_type)
            if spec is None:
                dropped += 1
                continue
            entity = await EntityRepository(spec).get_by_id(
                session, entity_id, include_deleted=include_deleted
            )
            if entity is None:
                dropped += 1
                continue
            entities_by_type.setdefault(entity_type, []).append(
                entity_to_om_dict(entity, fields=fields_set or None)
            )
        return {"entitiesByType": entities_by_type, "droppedCount": dropped}

    async def remove_edges_by_source(
        self,
        session: AsyncSession,
        *,
        collection: str,
        ref: str,
        lineage_source: str,
        pipeline_fqn: str | None = None,
    ) -> int:
        """按来源清理入边：to 端 + edge_json.source 匹配删除

        pipeline 系来源（PipelineLineage/OpenLineage）支持可选 pipelineFQN 追加
        精确过滤；实体不存在 404（by-name 含软删实体，OM Include.ALL 语义）。
        """
        if lineage_source not in LINEAGE_SOURCES:
            raise EntityValidationError(f"非法血缘来源 source: {lineage_source}")
        entity = await self._resolve(session, collection, ref, include_deleted=True)
        conditions = [
            EntityRelationEdge.relation == LINEAGE_RELATION,
            EntityRelationEdge.to_id == entity.id,
            EntityRelationEdge.tenant_id == TenantContext.get_tenant_id(),
            jsonb_extract_text(EntityRelationEdge.edge_json, "source") == lineage_source,
        ]
        if pipeline_fqn and lineage_source in ("PipelineLineage", "OpenLineage"):
            conditions.append(
                jsonb_extract_text(
                    EntityRelationEdge.edge_json, "pipeline", "fullyQualifiedName"
                )
                == pipeline_fqn
            )
        result = await session.execute(delete(EntityRelationEdge).where(*conditions))
        return result.rowcount or 0

    async def _find_edge(self, session: AsyncSession, from_id: str, to_id: str):
        query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == LINEAGE_RELATION,
            EntityRelationEdge.from_id == from_id,
            EntityRelationEdge.to_id == to_id,
        )
        result = await session.execute(query)
        return result.scalars().first()

    async def _resolve(self, session: AsyncSession, collection: str, ref: str, *, include_deleted: bool = False):
        """按集合 + id/FQN 解析实体

        「含 '.' 视为 FQN」是启发式：服务类实体（如 smoke-pg）的 FQN 本身不含点，
        会被误判为 id。两种口径都查、任一命中即得。
        """
        spec = _spec_for(collection)
        if spec is None:
            raise EntityNotFoundError(f"未知实体类型/集合: {collection}")
        repository = EntityRepository(spec)
        if "." in ref:
            entity = await repository.get_by_fqn(session, ref, include_deleted=include_deleted)
            if entity is None:
                entity = await repository.get_by_id(session, ref, include_deleted=include_deleted)
        else:
            entity = await repository.get_by_id(session, ref, include_deleted=include_deleted)
            if entity is None:
                entity = await repository.get_by_fqn(session, ref, include_deleted=include_deleted)
        if entity is None:
            raise EntityNotFoundError(f"{spec.entity_type} 不存在: {ref}")
        return entity

    @staticmethod
    def _entity_type(collection: str) -> str:
        spec = _spec_for(collection)
        if spec is None:
            raise EntityNotFoundError(f"未知实体类型/集合: {collection}")
        return spec.entity_type

    async def _infer_pipeline_ref(self, session: AsyncSession, entity) -> dict | None:
        """边缺 pipeline 时的管线归因：按实体所属服务找该服务的血缘摄取管线

        vendor 血缘 source 写边不携带 pipeline 引用，而平台血缘视图口径为
        「管道驱动边」（edge_json.pipeline 非空才出图）——服务器端按 from 实体
        服务名（FQN 首段）归因到该服务的 DatabaseLineage 管线（多管线取 FQN
        最小者保持确定性），找不到不挂。
        """
        from framework.entity.registry import get_entity_spec

        fqn = entity.fully_qualified_name or ""
        service_fqn = fqn.split(".", 1)[0]
        if not service_fqn:
            return None
        repository = EntityRepository(get_entity_spec("ingestionPipeline"))
        result = await session.execute(
            select(repository.spec.model).where(
                repository.spec.model.deleted.is_(False),
                repository.spec.model.payload.contains(
                    {"sourceConfig": {"config": {"type": "DatabaseLineage"}}}
                ),
            )
        )
        candidates = list(result.scalars())
        if not candidates:
            return None
        # 管线 service 引用两形态：全量 {id,type,fullyQualifiedName} 与创建侧最小
        # {id,type}——最小形态按 id 回查服务实体补 fqn 再比对
        service_repo = EntityRepository(get_entity_spec("databaseService"))
        matched: list = []
        for row in candidates:
            service_ref = (row.payload or {}).get("service") or {}
            ref_fqn = service_ref.get("fullyQualifiedName")
            if not ref_fqn and service_ref.get("id"):
                service_entity = await service_repo.get_by_id(session, str(service_ref["id"]))
                ref_fqn = service_entity.fully_qualified_name if service_entity else None
            if ref_fqn == service_fqn:
                matched.append(row)
        if not matched:
            return None
        pipeline = min(matched, key=lambda row: row.fully_qualified_name)
        return {
            "id": str(pipeline.id),
            "type": "pipeline",
            "name": pipeline.name,
            "fullyQualifiedName": pipeline.fully_qualified_name,
        }


lineage_service = LineageService()
