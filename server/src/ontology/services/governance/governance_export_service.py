"""治理知识语料化导出（缺口③：治理面只读数据 → 个人文档库语料）

三种 kind 把治理知识叙述化为 Markdown，写对象存储后经 document inner
登记到创建人个人文档库（write-then-register，照 hermes 生成资产先例）。

| kind | 内容 | 权限码（既有读码，不新增） |
| --- | --- | --- |
| glossary | 术语全量叙述化（名称/定义/同义词/关联） | ontology:glossary:read |
| table_schema | 表资产遍历（FQN + columns 叙述化） | ontology:asset:read |
| quality_runbook | 质量测试定义清单模板化（人工补全段留白） | ontology:quality:read |

KB 入库不做自动提交（submit_to_kb 要求用户态+处理完成的文档）：导出落
创建人个人库即为 v1 交付，toast 引导用户稍后经文档库既有审核流自行提交。
"""

import logging
import uuid
from datetime import datetime, UTC

from sqlalchemy.ext.asyncio import AsyncSession

from framework.clients.document_client import get_document_client
from framework.common.ctx import get_tenant_id, get_user_id
from framework.storage.tenant_storage import TenantMinioStorage
from framework.entity.registry import ENTITY_REGISTRY

logger = logging.getLogger(__name__)

# kind → 中文文件名前缀
KIND_TITLES: dict[str, str] = {
    "glossary": "术语库",
    "table_schema": "表结构手册",
    "quality_runbook": "质量运维手册",
}

# 每批读取行数（治理面导出全量遍历）
_PAGE_SIZE = 500


class GovernanceExportError(Exception):
    """导出失败（非法 kind / 上下文缺失 / 空数据集）"""


async def _iter_entities(session: AsyncSession, entity_type: str):
    """按实体类型分页遍历未软删实体"""
    from ontology.services.entity.entity_repository import EntityRepository

    repository = EntityRepository(ENTITY_REGISTRY[entity_type])
    offset = 0
    while True:
        batch = await repository.list_entities(
            session, limit=_PAGE_SIZE, offset=offset
        )
        if not batch:
            return
        for entity in batch:
            yield entity
        offset += _PAGE_SIZE


def _max_version(versions: list) -> str:
    """导出数据集源版本号 = 最大 OM 小数版本（空集记 0.1 起步）"""
    if not versions:
        return "0.1"
    return str(max(versions))


def _header_lines(kind: str, stats: dict, source_version: str) -> list[str]:
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    title = KIND_TITLES[kind]
    summary = "、".join(f"{key}={value}" for key, value in stats.items())
    return [
        f"# {title}（治理知识导出）",
        "",
        f"> 源版本号：{source_version} ｜ 导出时间：{now} ｜ {summary}",
        "> 由 ontology 治理面导出，登记到创建人个人文档库；提交知识库请经文档库审核流。",
        "",
    ]


async def _collect_glossary(session: AsyncSession) -> tuple[list[str], dict, str]:
    lines: list[str] = ["## 术语总览", ""]
    versions: list = []
    count = 0

    async for term in _iter_entities(session, "glossaryTerm"):
        payload = term.payload or {}
        count += 1
        versions.append(term.version)
        display = payload.get("displayName") or term.name
        lines.append(f"### {display}")
        lines.append("")
        lines.append(f"- **名称**：{term.name}（FQN：`{term.fully_qualified_name}`）")
        synonyms = payload.get("synonyms") or []
        if synonyms:
            lines.append(f"- **同义词**：{'、'.join(str(item) for item in synonyms)}")
        glossary = (payload.get("glossary") or {}).get("fullyQualifiedName")
        if glossary:
            lines.append(f"- **所属术语表**：{glossary}")
        status = payload.get("status")
        if status:
            lines.append(f"- **状态**：{status}")
        description = payload.get("description")
        if description:
            lines.append("")
            lines.append(str(description))
        related = payload.get("relatedTerms") or []
        if related:
            refs = "、".join(
                str(
                    (item.get("fullyQualifiedName") if isinstance(item, dict) else item)
                    or ""
                )
                for item in related
            )
            lines.append(f"- **关联术语**：{refs}")
        lines.append("")

    stats = {"terms": count}
    return lines, stats, _max_version(versions)


async def _collect_table_schema(session: AsyncSession) -> tuple[list[str], dict, str]:
    lines: list[str] = ["## 表资产结构", ""]
    versions: list = []
    tables = 0
    columns_total = 0

    async for table in _iter_entities(session, "table"):
        payload = table.payload or {}
        tables += 1
        versions.append(table.version)
        display = payload.get("displayName") or table.name
        lines.append(f"### {display}")
        lines.append("")
        lines.append(f"- **FQN**：`{table.fully_qualified_name}`")
        description = payload.get("description")
        if description:
            lines.append(f"- **说明**：{description}")
        columns = payload.get("columns") or []
        if columns:
            columns_total += len(columns)
            lines.append("")
            lines.append("| 列名 | 类型 | 说明 |")
            lines.append("| --- | --- | --- |")
            for column in columns:
                if not isinstance(column, dict):
                    continue
                lines.append(
                    "| {name} | {type} | {desc} |".format(
                        name=str(column.get("name") or ""),
                        type=str(column.get("dataType") or column.get("dataTypeDisplay") or ""),
                        desc=str(column.get("description") or "").replace("|", "\\|").replace("\n", " "),
                    )
                )
        lines.append("")

    stats = {"tables": tables, "columns": columns_total}
    return lines, stats, _max_version(versions)


async def _collect_quality_runbook(session: AsyncSession) -> tuple[list[str], dict, str]:
    lines: list[str] = [
        "## 质量测试定义清单",
        "",
        "> 以下为平台登记的质量测试定义；每项的负责人/执行频率/处置步骤为",
        "> 人工补全段（留白待治理团队按实际运维约定填写）。",
        "",
    ]
    versions: list = []
    count = 0

    async for definition in _iter_entities(session, "testDefinition"):
        payload = definition.payload or {}
        count += 1
        versions.append(definition.version)
        display = payload.get("displayName") or definition.name
        lines.append(f"### {display}")
        lines.append("")
        lines.append(f"- **定义名**：{definition.name}")
        entity_type = payload.get("entityType")
        if entity_type:
            lines.append(f"- **适用实体类型**：{entity_type}")
        platforms = payload.get("testPlatforms") or []
        if platforms:
            lines.append(f"- **执行平台**：{'、'.join(str(item) for item in platforms)}")
        description = payload.get("description")
        if description:
            lines.append("")
            lines.append(str(description))
        lines.append("")
        lines.append("**人工补全段**：")
        lines.append("")
        lines.append("- 负责人：＿＿＿")
        lines.append("- 执行频率：＿＿＿")
        lines.append("- 失败处置步骤：＿＿＿")
        lines.append("")

    stats = {"test_definitions": count}
    return lines, stats, _max_version(versions)


_COLLECTORS = {
    "glossary": _collect_glossary,
    "table_schema": _collect_table_schema,
    "quality_runbook": _collect_quality_runbook,
}


async def export_governance_knowledge(session: AsyncSession, kind: str) -> dict:
    """导出主入口：渲染 Markdown → 写对象存储 → 登记创建人个人文档库。

    Returns:
        dict: {"document_id", "library_id", "name"}
    Raises:
        GovernanceExportError: 非法 kind / 上下文缺失 / 目标数据集为空 / 登记被拒
    """
    if kind not in _COLLECTORS:
        raise GovernanceExportError(f"不支持的导出类型：{kind}")

    tenant_id = get_tenant_id()
    user_id = get_user_id()
    if not tenant_id or not user_id:
        raise GovernanceExportError("导出需要租户与用户上下文")

    body_lines, stats, source_version = await _COLLECTORS[kind](session)
    if not stats or next(iter(stats.values())) == 0:
        raise GovernanceExportError("目标数据集为空，无治理知识可导出")

    content = "\n".join(
        _header_lines(kind, stats, source_version) + body_lines
    ).encode("utf-8")

    from framework.configs.settings import get_settings

    bucket = get_settings().oss.bucket
    key = f"ontology-export/{tenant_id}/{user_id}/{uuid.uuid4().hex}.md"
    await TenantMinioStorage.upload(
        bucket, key, content, content_type="text/markdown", skip_tenant=True
    )

    name = "{}-{}.md".format(
        KIND_TITLES[kind], datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    )
    registered = await get_document_client().register_file(
        session,
        {
            "tenant_id": tenant_id,
            "created_by": user_id,
            "bucket": bucket,
            "key": key,
            "name": name,
            "size": len(content),
            "mime_type": "text/markdown",
            "purpose": "ontology_governance_export",
        },
    )
    if not registered:
        raise GovernanceExportError("登记个人文档库被拒绝（创建人不存在/跨租户）")

    logger.info(
        "治理知识导出完成 kind=%s stats=%s document=%s",
        kind,
        stats,
        registered.get("document_id"),
    )
    return {
        "document_id": registered.get("document_id"),
        "library_id": registered.get("library_id"),
        "name": name,
        "stats": stats,
        "source_version": source_version,
    }
