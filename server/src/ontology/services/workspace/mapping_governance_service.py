"""映射治理服务（本体中心详情与映射治理增强 批 A）

修订历史读写与详情聚合。修订是追加型审计数据落关系表（om_mapping_revision），
映射主数据在 Fuseki 工作区图——写入走"尽力而为"：失败告警不抛，不回滚主操作。
"""

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Any

from ontology.models.workspace import OmMappingRevision
from ontology.services.workspace.graph_naming import CURRENT_APPLICATION

_revision_logger = logger.bind(name="mapping_governance")

DETAIL_REVISION_LIMIT = 20


async def record_mapping_revision(
    *,
    mapping_id: str,
    action: str,
    version: int,
    snapshot: dict[str, Any],
    operator_id: str | None = None,
    comment: str | None = None,
) -> None:
    """记修订（尽力而为）：独立短会话写入，失败告警不抛

    映射写入面（含 inner 面）均无 DB 会话语境（Fuseki 主数据），修订为
    附属审计面——内部短会话 + 吞错告警是设计裁定（计划 §1.1 尽力而为）。
    """
    # 延迟 import 防与 mapping_service 循环依赖
    from framework.database.core.engine import create_session

    try:
        session = create_session()
        try:
            row_no = (
                await session.execute(
                    select(OmMappingRevision.revision_no)
                    .where(
                        OmMappingRevision.mapping_id == mapping_id,
                    )
                    .order_by(OmMappingRevision.revision_no.desc())
                    .limit(1)
                )
            ).scalar()
            session.add(
                OmMappingRevision(
                    mapping_id=mapping_id,
                    application_id=CURRENT_APPLICATION.get(),
                    revision_no=(row_no or 0) + 1,
                    action=action,
                    version=version,
                    operator_id=operator_id or "system",
                    comment=comment,
                    snapshot=snapshot,
                )
            )
            await session.commit()
        finally:
            await session.close()
    except Exception:  # noqa: BLE001 尽力而为：主数据一致、仅缺修订记录
        # exception 级带堆栈：区分可接受的唯一约束撞号（并发）与环境故障
        _revision_logger.exception(f"映射修订记录写入失败: mapping={mapping_id} action={action}")


async def list_revisions(
    session: AsyncSession, mapping_id: str, limit: int = 50
) -> list[dict[str, Any]]:
    """修订历史（revision_no 倒序）"""
    rows = (
        (
            await session.execute(
                select(OmMappingRevision)
                .where(OmMappingRevision.mapping_id == mapping_id)
                .order_by(OmMappingRevision.revision_no.desc())
                .limit(max(1, min(int(limit), 200)))
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": row.id,
            "mappingId": row.mapping_id,
            "revisionNo": row.revision_no,
            "action": row.action,
            "version": row.version,
            "operatorId": row.operator_id,
            "comment": row.comment,
            "snapshot": row.snapshot,
            "createdAt": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


async def _check_table_column(
    session: AsyncSession, table_fqn: str, column: str | None
) -> dict[str, Any]:
    """表 FQN 存在性 + 列归属校验（列内嵌表 payload）"""
    from ontology.entities import ASSET_SPECS
    from ontology.services.entity.entity_repository import EntityRepository

    result: dict[str, Any] = {"sourceFieldMissing": True, "hint": None}
    entity = await EntityRepository(ASSET_SPECS["table"]).get_by_fqn(session, table_fqn)
    if entity is None:
        result["hint"] = f"元数据中未找到数据表「{table_fqn}」，请先采集入库或核对表 FQN"
        return result
    result["sourceFieldMissing"] = False
    result["table"] = {"fqn": entity.fully_qualified_name, "name": entity.name}
    if column is not None:
        columns = (entity.payload or {}).get("columns") or []
        names = {col.get("name") for col in columns if isinstance(col, dict)}
        if column not in names:
            result["sourceFieldMissing"] = True
            result["hint"] = f"表「{table_fqn}」中未找到列「{column}」"
            result["table"]["columnMissing"] = True
    return result


async def _check_metric(session: AsyncSession, metric_fqn: str) -> dict[str, Any]:
    from ontology.entities import METRIC_SPEC
    from ontology.services.entity.entity_repository import EntityRepository

    entity = await EntityRepository(METRIC_SPEC).get_by_fqn(session, metric_fqn)
    if entity is None:
        return {
            "sourceFieldMissing": True,
            "hint": f"元数据中未找到指标「{metric_fqn}」，请核对指标 FQN",
        }
    return {
        "sourceFieldMissing": False,
        "metric": {"fqn": entity.fully_qualified_name, "name": entity.name},
    }


def _parse_source_field(
    source_field: str, source_type: str | None
) -> tuple[str, str, str | None]:
    """解析来源字段定位：表FQN.列名（≥3 段）或指标 FQN"""
    if source_type and "METRIC" in str(source_type).upper():
        return "METRIC", source_field, None
    parts = source_field.split(".")
    if len(parts) >= 3:
        return "COLUMN", ".".join(parts[:-1]), parts[-1]
    if source_type and "COLUMN" in str(source_type).upper():
        return "COLUMN", source_field, None
    return "UNKNOWN", source_field, None


async def get_mapping_detail(session: AsyncSession, mapping_id: str) -> dict[str, Any]:
    """详情聚合：图为主（基础信息/目标属性/审核信息）、表为辅（修订历史）"""
    # 延迟 import 防循环依赖
    from ontology.services.workspace.mapping_service import ontology_mapping_service
    from ontology.services.workspace.model_service import ontology_model_service

    base = await ontology_mapping_service.get_mapping(mapping_id)

    property_info: dict[str, Any] | None = None
    for prop in await ontology_model_service.list_properties():
        if str(prop.get("uri")) == base.get("targetProperty"):
            property_info = {
                "uri": prop.get("uri"),
                "label": prop.get("label"),
                "domain": prop.get("domain") or [],
                "range": prop.get("range") or [],
            }
            break

    kind, fqn, column = _parse_source_field(
        str(base.get("sourceField") or ""), base.get("sourceType")
    )
    if kind == "COLUMN":
        source_check = await _check_table_column(session, fqn, column)
    elif kind == "METRIC":
        source_check = await _check_metric(session, fqn)
    else:
        source_check = {"sourceFieldMissing": False, "hint": None}

    revisions = await list_revisions(session, mapping_id, limit=DETAIL_REVISION_LIMIT)

    return {
        **base,
        "targetPropertyInfo": property_info,
        "sourceFieldCheck": {
            "kind": kind,
            "fqn": fqn,
            "column": column,
            **source_check,
        },
        "revisions": revisions,
    }
