"""数据面 payload 内嵌端点业务（design.md D1 内嵌三分法）

joins/customMetric/columns(dataModel/pipelineObservability/inspectionQuery 均
内嵌实体 payload，写路径统一走 repository.update_entity（版本随写递增），
禁止绕过引擎直改 payload。
"""

import datetime as _dt

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.entity.registry import ENTITY_REGISTRY

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.models.entity_relation import EntityRelationEdge
from ontology.registry import get_entity_spec
from ontology.services.entity.entity_edge_service import (
    DIRECTION_IN,
    DIRECTION_OUT,
    RELATION_PORT,
    RELATION_USAGE,
    entity_edge_service,
)
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import entity_to_om_dict


class DataPlaneService:
    """payload 内嵌字段的读写业务（spec 无关，按 repository 驱动）"""

    # ------------------------------------------------------------------
    # joins（OM PutJoin：按列/表对增量合并 dailyCount，30 天窗口）
    # ------------------------------------------------------------------

    async def set_joins(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, joins
    ):
        """上游 TableRepository.addJoins 语义：payload.joinsDaily 按（层级， 列， 对端）
        对增量合并 dailyCount（同日期替换、30 天窗口 [today-30, today] 越界 400），
        payload.joins 物化为 OM 读形状（30 天求和）；整体替换会让每日增量互相抹历史"""
        entity = await repository.require_by_id(session, entity_id)
        column_joins, direct_joins = self._parse_joins_body(joins)
        start_date = self._joins_start_date(joins)
        today = _dt.date.today()
        if not (today - _dt.timedelta(days=30) <= start_date <= today):
            raise EntityValidationError(
                f"startDate 只能是近 30 天内日期: {start_date.isoformat()}"
            )
        daily: dict[tuple, list] = {}
        for entry in (entity.payload or {}).get("joinsDaily") or []:
            key = (entry.get("kind"), entry.get("columnName"), entry.get("peerFqn"))
            daily[key] = [
                item for item in (entry.get("dailyCounts") or []) if isinstance(item, dict)
            ]

        def _merge(kind: str, column_name: str | None, peers: list[dict]):
            table_fqn = entity.fully_qualified_name
            for peer in peers:
                peer_fqn = str(peer.get("fullyQualifiedName") or "").strip()
                if not peer_fqn:
                    continue
                count = int(peer.get("joinCount") or 0)
                key = (kind, column_name, peer_fqn)
                counts = [
                    item
                    for item in daily.get(key, [])
                    if str(item.get("date")) != start_date.isoformat()
                ]
                counts.append({"date": start_date.isoformat(), "count": count})
                daily[key] = counts

        for join in column_joins:
            _merge("column", join.get("columnName"), join.get("joinedWith") or [])
        _merge("table", None, direct_joins)

        window_start = (today - _dt.timedelta(days=30)).isoformat()
        today_iso = today.isoformat()

        def _pruned(key):
            return [
                item
                for item in daily[key]
                if window_start <= str(item.get("date")) <= today_iso
            ]

        payload = {**(entity.payload or {}), "joinsDaily": [
            {
                "kind": kind,
                "columnName": column_name,
                "peerFqn": peer_fqn,
                "dailyCounts": _pruned((kind, column_name, peer_fqn)),
            }
            for (kind, column_name, peer_fqn) in sorted(daily, key=repr)
        ]}
        payload["joins"] = self._materialize_joins(payload["joinsDaily"], today)
        return await repository.update_entity(session, entity.id, payload=payload)

    @staticmethod
    def _parse_joins_body(joins) -> tuple[list, list]:
        """两种写面形状归一：vendor TableJoins{columnJoins, directTableJoins} 与
        前端 {joins: [{columnName, joinedWith}]}（无 columnName 视为表级直连）"""
        if isinstance(joins, dict) and "joins" in joins and "columnJoins" not in joins:
            entries = joins.get("joins") or []
            column_joins = [
                entry for entry in entries if isinstance(entry, dict) and entry.get("columnName")
            ]
            direct_joins = [
                {"fullyQualifiedName": item.get("fullyQualifiedName"), "joinCount": item.get("joinCount")}
                for entry in entries
                if isinstance(entry, dict) and not entry.get("columnName")
                for item in entry.get("joinedWith") or []
            ]
            return column_joins, direct_joins
        if isinstance(joins, dict):
            return joins.get("columnJoins") or [], joins.get("directTableJoins") or []
        return [], []

    @staticmethod
    def _joins_start_date(joins):
        raw = joins.get("startDate") if isinstance(joins, dict) else None
        if isinstance(raw, str) and raw:
            return _dt.date.fromisoformat(raw)
        return _dt.date.today()

    @staticmethod
    def _materialize_joins(daily_entries: list[dict], today) -> dict:
        """joinsDaily → OM TableJoins 读形状（30 天窗口求和，上游 getJoins 同构）"""
        window_start = today - _dt.timedelta(days=30)
        column_map: dict[str, dict[str, int]] = {}
        direct_map: dict[str, int] = {}
        for entry in daily_entries:
            peer_fqn = entry.get("peerFqn")
            if not peer_fqn:
                continue
            total = sum(
                int(item.get("count") or 0)
                for item in entry.get("dailyCounts") or []
                if isinstance(item, dict)
                and str(item.get("date")) >= window_start.isoformat()
            )
            if entry.get("kind") == "column" and entry.get("columnName"):
                column_map.setdefault(str(entry["columnName"]), {})[peer_fqn] = total
            else:
                direct_map[peer_fqn] = total
        return {
            "startDate": window_start.isoformat(),
            "dayCount": 30,
            "columnJoins": [
                {
                    "columnName": column_name,
                    "joinedWith": [
                        {"fullyQualifiedName": peer, "joinCount": count}
                        for peer, count in sorted(peers.items())
                    ],
                }
                for column_name, peers in sorted(column_map.items())
            ],
            "directTableJoins": [
                {"fullyQualifiedName": peer, "joinCount": count}
                for peer, count in sorted(direct_map.items())
            ],
        }

    # ------------------------------------------------------------------
    # customMetric（表级 columnName=None；列级带 columnName，同名同列幂等替换）
    # ------------------------------------------------------------------

    async def upsert_custom_metric(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, metric: dict
    ):
        entity = await repository.require_by_id(session, entity_id)
        name = metric.get("name")
        if not name:
            raise EntityNotFoundError("customMetric name 为必填字段")
        column_name = metric.get("columnName")
        metrics = [
            m
            for m in (entity.payload or {}).get("customMetrics", [])
            if not (m.get("name") == name and m.get("columnName") == column_name)
        ]
        metrics.append({**metric, "columnName": column_name})
        payload = {**(entity.payload or {}), "customMetrics": metrics}
        return await repository.update_entity(session, entity.id, payload=payload)

    async def delete_custom_metric(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        entity_id: str,
        metric_name: str,
        column_name: str | None = None,
    ):
        """表级删除仅移除 columnName=None 的同名指标；列级删除仅移除该列下指标"""
        entity = await repository.require_by_id(session, entity_id)
        existing = (entity.payload or {}).get("customMetrics", [])
        remaining = [
            m
            for m in existing
            if not (
                m.get("name") == metric_name and m.get("columnName") == column_name
            )
        ]
        if len(remaining) == len(existing):
            raise EntityNotFoundError(
                f"customMetric 不存在: {metric_name}（column={column_name}）"
            )
        payload = {**(entity.payload or {}), "customMetrics": remaining}
        return await repository.update_entity(session, entity.id, payload=payload)

    # ------------------------------------------------------------------
    # columns（payload 内嵌查询与搜索，无写入端点——列定义随实体整体更新）
    # ------------------------------------------------------------------

    @staticmethod
    def search_columns(
        columns: list[dict], keyword: str | None, limit: int, offset: int
    ) -> tuple[list[dict], int]:
        """按名称模糊过滤（大小写不敏感）+ 名称排序 + 偏移分页"""
        items = columns or []
        if keyword:
            lowered = keyword.lower()
            items = [
                c
                for c in items
                if lowered in str(c.get("name", "")).lower()
                or lowered in str(c.get("displayName", "") or "").lower()
            ]
        items = sorted(items, key=lambda c: str(c.get("name", "")))
        total = len(items)
        return items[offset : offset + limit], total

    # OM Column 可更新字段（PATCH /columns/name 收敛于此：身份/类型/层级字段禁改）
    _COLUMN_EDITABLE_KEYS = ("displayName", "description", "constraint", "tags")

    async def update_column(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        entity,
        column_fqn: str,
        patch: dict,
        *,
        user_id: str | None = None,
    ) -> dict:
        """按 FQN（裸 name 兜底）定位内嵌列并按键合并更新；显式 null 清除键；
        版本随表实体写递增，返回更新后的列 dict"""
        columns = list((entity.payload or {}).get("columns") or [])
        # 平台存储不落列级 FQN（读出才按表 FQN 物化），前端回传物化 FQN 须按
        # 列名尾段命中裸存储列（仅比 name 键会恒 404，2026-11-21 连接库实录）
        tail_name = column_fqn.rpartition(".")[2] or column_fqn
        index = next(
            (
                i
                for i, c in enumerate(columns)
                if isinstance(c, dict)
                and (
                    c.get("fullyQualifiedName") == column_fqn
                    or c.get("name") in (column_fqn, tail_name)
                )
            ),
            None,
        )
        if index is None:
            raise EntityNotFoundError(f"列不存在: {column_fqn}")
        before_column = dict(columns[index])
        column = dict(columns[index])
        for key in self._COLUMN_EDITABLE_KEYS:
            if key not in patch:
                continue
            if patch[key] is None:
                column.pop(key, None)
            else:
                column[key] = patch[key]
        columns[index] = column
        # 列标签兜底：vendor Table 模型要求 tags[].labelType/state 必填，
        # 缺字段会让采集 yield 崩溃 → markDeletedTables 对账误软删（2026-11-22 事故）
        for tag in column.get("tags") or []:
            if isinstance(tag, dict):
                tag.setdefault("labelType", "Manual")
                tag.setdefault("state", "Confirmed")
        payload = {**(entity.payload or {}), "columns": columns}
        await repository.update_entity(session, entity.id, payload=payload)
        # 列基础信息变更写活动信息流（about 指向所属表；列非独立实体）
        from ontology.services.collaboration.change_feed import record_entity_change

        await record_entity_change(
            session,
            entity_type="table",
            entity_id=entity.id,
            entity_fqn=entity.fully_qualified_name,
            before=before_column,
            after=column,
            user_id=user_id,
            subject=f"列 {column.get('displayName') or column.get('name') or column_fqn}",
        )
        return column

    # ------------------------------------------------------------------
    # dataModel（整体挂载/替换）
    # ------------------------------------------------------------------

    async def set_data_model(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, data_model: dict
    ):
        entity = await repository.require_by_id(session, entity_id)
        payload = {**(entity.payload or {}), "dataModel": data_model}
        return await repository.update_entity(session, entity.id, payload=payload)

    # ------------------------------------------------------------------
    # pipelineObservability（列表字段，按 pipelineFqn 增删）
    # ------------------------------------------------------------------

    async def get_pipeline_observability(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str
    ) -> list[dict]:
        entity = await repository.require_by_id(session, entity_id)
        return list((entity.payload or {}).get("pipelineObservability", []))

    async def put_pipeline_observability(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        entity_id: str,
        observability,
    ) -> list[dict]:
        """整体替换观测配置列表（OM PUT 语义）"""
        entity = await repository.require_by_id(session, entity_id)
        entries = list(observability or [])
        payload = {**(entity.payload or {}), "pipelineObservability": entries}
        await repository.update_entity(session, entity.id, payload=payload)
        return entries

    async def upsert_pipeline_observability_entry(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        entity_id: str,
        pipeline_fqn: str,
        entry: dict,
    ) -> list[dict]:
        """按 pipelineFqn 幂等 upsert 单条观测配置（同名整体替换）"""
        entity = await repository.require_by_id(session, entity_id)
        entries = [
            e
            for e in (entity.payload or {}).get("pipelineObservability", [])
            if e.get("pipelineFqn") != pipeline_fqn
        ]
        entries.append({**entry, "pipelineFqn": pipeline_fqn})
        payload = {**(entity.payload or {}), "pipelineObservability": entries}
        await repository.update_entity(session, entity.id, payload=payload)
        return entries

    async def delete_pipeline_observability(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        entity_id: str,
        pipeline_fqn: str | None = None,
    ) -> list[dict]:
        """pipelineFqn 为空清空全部，否则仅移除该管线条目（不存在 404）"""
        entity = await repository.require_by_id(session, entity_id)
        existing = list((entity.payload or {}).get("pipelineObservability", []))
        if pipeline_fqn is None:
            remaining: list[dict] = []
        else:
            remaining = [
                e for e in existing if e.get("pipelineFqn") != pipeline_fqn
            ]
            if len(remaining) == len(existing):
                raise EntityNotFoundError(f"pipelineObservability 不存在: {pipeline_fqn}")
        payload = {**(entity.payload or {}), "pipelineObservability": remaining}
        await repository.update_entity(session, entity.id, payload=payload)
        return remaining

    # ------------------------------------------------------------------
    # inspectionQuery（testCase 检查查询，整体设置）
    # ------------------------------------------------------------------

    async def set_inspection_query(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, inspection: dict
    ):
        entity = await repository.require_by_id(session, entity_id)
        payload = {**(entity.payload or {}), "inspectionQuery": inspection}
        return await repository.update_entity(session, entity.id, payload=payload)

    # ------------------------------------------------------------------
    # profilerConfig（tableProfilerConfig/databaseSchemaProfilerConfig，
    # OM 形态为实体字段，走 payload 内嵌写通道）
    # ------------------------------------------------------------------

    async def set_payload_section(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        entity_id: str,
        section: str,
        value,
    ):
        entity = await repository.require_by_id(session, entity_id)
        payload = {**(entity.payload or {}), section: value}
        return await repository.update_entity(session, entity.id, payload=payload)

    async def clear_payload_section(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, section: str
    ):
        """移除 payload 指定字段；字段本就不存在时 404（明确报错不假成功）"""
        entity = await repository.require_by_id(session, entity_id)
        payload = dict(entity.payload or {})
        if section not in payload:
            raise EntityNotFoundError(f"{section} 未配置: {entity_id}")
        payload.pop(section)
        return await repository.update_entity(session, entity.id, payload=payload)

    async def get_payload_section(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, section: str
    ):
        entity = await repository.require_by_id(session, entity_id)
        return (entity.payload or {}).get(section)

    # ------------------------------------------------------------------
    # query usage（queryUsedIn 走 usageOf 边；users/usedBy 为引用列表走 payload）
    # ------------------------------------------------------------------

    async def add_query_usage(
        self,
        session: AsyncSession,
        query_repository: EntityRepository,
        query_id: str,
        entity_refs: list[dict],
    ) -> list[EntityRelationEdge]:
        """queryUsedIn 增边（幂等）：body 为 [{id, type}] 引用列表"""
        query = await query_repository.require_by_id(session, query_id)
        added = []
        for ref in entity_refs or []:
            target_id = ref.get("id")
            target_type = ref.get("type")
            if not target_id or not target_type:
                raise EntityNotFoundError("usage 引用需包含 id 与 type")
            target_repo = EntityRepository(get_entity_spec(target_type))
            target = await target_repo.require_by_id(session, target_id)
            edge, created = await entity_edge_service.add_edge(
                session,
                relation=RELATION_USAGE,
                from_id=query.id,
                from_entity=query_repository.spec.entity_type,
                to_id=target.id,
                to_entity=target_type,
                tenant_id=query.tenant_id,
            )
            if created:
                added.append(edge)
        return added

    async def remove_query_usage(
        self,
        session: AsyncSession,
        query_repository: EntityRepository,
        query_id: str,
        entity_refs: list[dict],
    ) -> int:
        """queryUsedIn 删边；返回实际移除边数"""
        query = await query_repository.require_by_id(session, query_id)
        removed = 0
        for ref in entity_refs or []:
            if await entity_edge_service.remove_edge(
                session,
                relation=RELATION_USAGE,
                from_id=query.id,
                to_id=ref.get("id"),
            ):
                removed += 1
        return removed

    async def list_query_usage(
        self, session: AsyncSession, query_repository: EntityRepository, query_id: str
    ) -> list[EntityRelationEdge]:
        query = await query_repository.require_by_id(session, query_id)
        return await entity_edge_service.list_edges(
            session, relation=RELATION_USAGE, from_id=query.id
        )

    async def add_query_users(
        self,
        session: AsyncSession,
        query_repository: EntityRepository,
        query_id: str,
        field: str,
        values: list[str],
    ) -> list[str]:
        """users/usedBy 引用列表合并（去重幂等），field 取 "users" 或 "usedBy\""""
        query = await query_repository.require_by_id(session, query_id)
        payload = dict(query.payload or {})
        merged = list(dict.fromkeys([*(payload.get(field) or []), *(values or [])]))
        payload[field] = merged
        await query_repository.update_entity(session, query.id, payload=payload)
        return merged

    # ------------------------------------------------------------------
    # queryCost（vendor publish_query_cost 写面；payload 单槽保留最新记录）
    # ------------------------------------------------------------------

    async def put_query_cost_record(
        self, session: AsyncSession, repository: EntityRepository, body: dict
    ):
        """OM QueryCostRecord 上报落库：按 queryReference.id 挂 query payload

        上游为独立实体行；本项目 payload 内嵌单槽保留最新记录（usage 管线
        每轮整报，前端展示最新成本语义等价）。
        """
        query_ref = body.get("queryReference") or {}
        query_id = query_ref.get("id")
        if not query_id:
            raise EntityNotFoundError("queryReference.id 为必填字段")
        record = {
            key: body.get(key)
            for key in ("timestamp", "cost", "count", "totalDuration")
            if body.get(key) is not None
        }
        query = await repository.require_by_id(session, str(query_id))
        payload = {**(query.payload or {}), "queryCost": record}
        return await repository.update_entity(session, query.id, payload=payload)

    # ------------------------------------------------------------------
    # dataProduct ports（portOf 边 + 方向语义：in=inputPorts / out=outputPorts）
    # ------------------------------------------------------------------

    async def add_product_ports(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        product_id: str,
        direction: str,
        entity_refs: list[dict],
    ) -> EntityRelationEdge:
        """端口加边（幂等）：direction 取 in/out；重复添加原样成功"""
        if direction not in (DIRECTION_IN, DIRECTION_OUT):
            raise EntityNotFoundError(f"非法端口方向: {direction}")
        product = await repository.require_by_id(session, product_id)
        last_edge = None
        for ref in entity_refs or []:
            target_id = ref.get("id")
            target_type = ref.get("type")
            if not target_id or not target_type:
                raise EntityNotFoundError("ports 引用需包含 id 与 type")
            target_repo = EntityRepository(get_entity_spec(target_type))
            target = await target_repo.require_by_id(session, target_id)
            edge, _created = await entity_edge_service.add_edge(
                session,
                relation=RELATION_PORT,
                from_id=target.id,
                from_entity=target_type,
                to_id=product.id,
                to_entity=repository.spec.entity_type,
                edge_json={"direction": direction},
                tenant_id=product.tenant_id,
            )
            last_edge = edge
        return last_edge

    async def remove_product_ports(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        product_id: str,
        direction: str,
        entity_refs: list[dict],
    ) -> int:
        """端口删边（幂等）：方向不匹配或边不存在均静默跳过，返回删除边数"""
        if direction not in (DIRECTION_IN, DIRECTION_OUT):
            raise EntityNotFoundError(f"非法端口方向: {direction}")
        product = await repository.require_by_id(session, product_id)
        removed = 0
        for ref in entity_refs or []:
            edges = await entity_edge_service.list_edges(
                session,
                relation=RELATION_PORT,
                from_id=ref.get("id"),
                to_id=product.id,
                direction=direction,
            )
            for edge in edges:
                await session.delete(edge)
                removed += 1
        if removed:
            await session.flush()
        return removed

    async def list_product_ports(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        product_id: str,
        direction: str,
    ) -> list[dict]:
        """按方向列出端口引用（{id, type} 列表）"""
        product = await repository.require_by_id(session, product_id)
        edges = await entity_edge_service.list_edges(
            session, relation=RELATION_PORT, to_id=product.id, direction=direction
        )
        return [{"id": e.from_id, "type": e.from_entity} for e in edges]

    # ------------------------------------------------------------------
    # 术语资产列表（term 挂载于实体 tags/terms 引用，跨集合 JSONB 扫描）
    # ------------------------------------------------------------------

    async def term_assets(
        self,
        session: AsyncSession,
        term_repository: EntityRepository,
        term_id_or_fqn: str,
        *,
        entity_type_filter: str | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """列出挂载该术语的实体（类型过滤 + 偏移分页），按名称排序"""
        term = await term_repository.get_by_id(session, term_id_or_fqn)
        if term is None:
            term = await term_repository.get_by_fqn(session, term_id_or_fqn)
        if term is None:
            raise EntityNotFoundError(f"glossaryTerm 不存在: {term_id_or_fqn}")
        term_fqn = term.fully_qualified_name

        assets: list = []
        for spec in ENTITY_REGISTRY.values():
            if entity_type_filter and spec.entity_type != entity_type_filter:
                continue
            model = spec.model
            conditions = [
                model.deleted.is_(False),
                or_(
                    model.payload.contains({"tags": [{"tagFQN": term_fqn}]}),
                    model.payload.contains({"terms": [{"id": term.id}]}),
                ),
            ]
            if "entity_type" in model.__table__.columns:
                conditions.append(model.entity_type == spec.entity_type)
            result = await session.execute(select(model).where(*conditions))
            assets.extend(result.scalars().all())

        assets.sort(key=lambda e: str(e.name))
        total = len(assets)
        return [
            entity_to_om_dict(entity) for entity in assets[offset : offset + limit]
        ], total


data_plane_service = DataPlaneService()
