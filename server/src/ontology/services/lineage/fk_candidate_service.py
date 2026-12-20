"""FK→血缘候选：从表 payload 外键约束实时派生候选血缘边

设计见 docs/designs/ONTOLOGY外键转血缘候选的设计与实施计划.md。
语义裁定：FK 是参照完整性而非数据流，仅以「候选+人工确认+fkConstraint 标注」入库；
标注同时是清理重跑的身份键（DELETE 仅删 fkConstraint 边，不触碰手工/代理边）。
方向语义：from=被引用表（上游），to=引用方表（下游），与 OM PUT /lineage 一致。
"""

from collections.abc import Iterator

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.ctx import get_user_id
from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.common.jsonb_utils import jsonb_extract
from ontology.models.asset import TableEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.lineage.lineage_service import (
    LINEAGE_RELATION,
    _now_millis,
    lineage_service,
)

FK_DERIVED_DESCRIPTION = "外键引用派生血缘"


def _table_fqn_of_column(column_fqn: str) -> str:
    return column_fqn.rsplit(".", 1)[0]


def _service_of(fqn: str) -> str:
    return fqn.split(".", 1)[0]


def _iter_fk_pairs(tables: dict[str, TableEntity]) -> Iterator[tuple[str, str, list[str], list[str]]]:
    """扫全部表 payload.tableConstraints，产出 (被引用表FQN, 本表FQN, 本表列FQN, 被引用列FQN)"""
    for to_fqn, table in tables.items():
        for constraint in (table.payload or {}).get("tableConstraints") or []:
            if constraint.get("constraintType") != "FOREIGN_KEY":
                continue
            referred = [c for c in constraint.get("referredColumns") or [] if c]
            if not referred or "." not in str(referred[0]):
                continue
            columns = [c for c in constraint.get("columns") or [] if c]
            yield _table_fqn_of_column(str(referred[0])), to_fqn, columns, referred


def _error(key: str, detail: str) -> dict:
    return {"key": key, "result": "error", "detail": detail}


class FkCandidateService:
    async def list_candidates(self, session: AsyncSession, service: str | None = None) -> dict:
        """实时派生候选（零持久化）：new/linked/invalid 三态分类"""
        query = select(TableEntity).where(TableEntity.deleted.is_(False))
        if service:
            query = query.where(TableEntity.fully_qualified_name.like(f"{service}.%"))
        result = await session.execute(query)
        tables = {e.fully_qualified_name: e for e in result.scalars().all()}

        linked_rows = await session.execute(
            select(EntityRelationEdge.from_id, EntityRelationEdge.to_id).where(
                EntityRelationEdge.relation == LINEAGE_RELATION
            )
        )
        linked_pairs = set(linked_rows.all())

        merged: dict[str, dict] = {}
        for from_fqn, to_fqn, columns, referred in _iter_fk_pairs(tables):
            key = f"{from_fqn}|{to_fqn}"
            entry = merged.get(key)
            if entry is None:
                entry = merged[key] = {
                    "key": key,
                    "from": {"fqn": from_fqn, "name": from_fqn.rsplit(".", 1)[-1]},
                    "to": {"fqn": to_fqn, "name": to_fqn.rsplit(".", 1)[-1]},
                    "constraintColumns": [],
                    "referredColumns": [],
                    "status": "new",
                }
            for column in columns:
                if column not in entry["constraintColumns"]:
                    entry["constraintColumns"].append(column)
            for column in referred:
                if column not in entry["referredColumns"]:
                    entry["referredColumns"].append(column)

        candidates: list[dict] = []
        for key in sorted(merged):
            entry = merged[key]
            from_entity = tables.get(entry["from"]["fqn"])
            if entry["from"]["fqn"] == entry["to"]["fqn"]:
                entry["status"] = "invalid"
                entry["reason"] = "自引用外键（自环）"
            elif _service_of(entry["from"]["fqn"]) != _service_of(entry["to"]["fqn"]):
                entry["status"] = "invalid"
                entry["reason"] = "跨服务引用"
            elif from_entity is None:
                entry["status"] = "invalid"
                entry["reason"] = "被引用表未采集"
            elif (from_entity.id, tables[entry["to"]["fqn"]].id) in linked_pairs:
                entry["status"] = "linked"
            candidates.append(entry)

        summary: dict[str, int] = {"new": 0, "linked": 0, "invalid": 0}
        for entry in candidates:
            summary[entry["status"]] += 1
        return {"service": service, "candidates": candidates, "summary": summary}

    async def confirm_candidates(self, session: AsyncSession, candidates: list[dict]) -> dict:
        """批量确认：服务端按 fqn 对重派生列对（不信任客户端），逐条幂等入库"""
        if not isinstance(candidates, list) or not candidates:
            raise EntityValidationError("candidates 必须为非空数组")
        results: list[dict] = []
        summary = {"created": 0, "merged": 0, "error": 0}
        for item in candidates:
            from_fqn = str((item or {}).get("fromFqn") or "")
            to_fqn = str((item or {}).get("toFqn") or "")
            key = f"{from_fqn}|{to_fqn}"
            if not (from_fqn and to_fqn):
                results.append(_error(key, "fromFqn/toFqn 必填"))
                summary["error"] += 1
                continue
            try:
                annotation, from_entity, to_entity = await self._rederive(
                    session, from_fqn, to_fqn
                )
                if annotation is None:
                    raise EntityValidationError(
                        "候选已失效：两端实体缺失或外键约束不存在"
                    )
                existing = await lineage_service._find_edge(session, from_entity.id, to_entity.id)
                if existing is not None and not (existing.edge_json or {}).get("fkConstraint"):
                    # 同向边由手工/管线撰写（无 FK 标注）时不归 FK 通道管理，拒绝合并防污染
                    raise EntityValidationError("同向已存在非外键派生的血缘边，确认被拒绝")
                await lineage_service.add_edge(
                    session,
                    from_collection="table",
                    from_ref=from_fqn,
                    to_collection="table",
                    to_ref=to_fqn,
                    description=FK_DERIVED_DESCRIPTION,
                    source="Manual",
                    fk_constraint=annotation,
                )
                outcome = "merged" if existing is not None else "created"
                results.append({"key": key, "result": outcome})
                summary[outcome] += 1
            except (EntityValidationError, EntityNotFoundError, EntityConflictError) as exc:
                results.append(_error(key, str(exc)))
                summary["error"] += 1
        return {"results": results, "summary": summary}

    async def _rederive(
        self, session: AsyncSession, from_fqn: str, to_fqn: str
    ) -> tuple[dict | None, object, object]:
        """按 fqn 对复核外键约束并组装 fkConstraint 标注；无有效约束返回 (None, None, None)"""
        from_entity = await lineage_service._resolve(session, "table", from_fqn)
        to_entity = await lineage_service._resolve(session, "table", to_fqn)
        constraint_columns: list[str] = []
        referred_columns: list[str] = []
        for constraint in (to_entity.payload or {}).get("tableConstraints") or []:
            if constraint.get("constraintType") != "FOREIGN_KEY":
                continue
            referred = [c for c in constraint.get("referredColumns") or [] if c]
            if not referred or _table_fqn_of_column(str(referred[0])) != from_fqn:
                continue
            for column in constraint.get("columns") or []:
                if column and column not in constraint_columns:
                    constraint_columns.append(column)
            for column in referred:
                if column and column not in referred_columns:
                    referred_columns.append(column)
        if not referred_columns:
            return None, None, None
        annotation: dict = {
            "constraintColumns": constraint_columns,
            "referredColumns": referred_columns,
            "derivedAt": _now_millis(),
        }
        derived_by = get_user_id()
        if derived_by:
            annotation["derivedBy"] = derived_by
        return annotation, from_entity, to_entity

    async def remove_fk_edges(self, session: AsyncSession, service: str | None = None) -> dict:
        """清理 FK 派生边（edge_json.fkConstraint 存在），service 过滤 from 端表前缀"""
        conditions = [
            EntityRelationEdge.relation == LINEAGE_RELATION,
            EntityRelationEdge.tenant_id == TenantContext.get_tenant_id(),
            jsonb_extract(EntityRelationEdge.edge_json, "fkConstraint").isnot(None),
        ]
        if service:
            table_ids = select(TableEntity.id).where(
                TableEntity.deleted.is_(False),
                TableEntity.fully_qualified_name.like(f"{service}.%"),
            )
            conditions.append(EntityRelationEdge.from_id.in_(table_ids))
        result = await session.execute(delete(EntityRelationEdge).where(*conditions))
        return {"removed": result.rowcount or 0}


fk_candidate_service = FkCandidateService()
