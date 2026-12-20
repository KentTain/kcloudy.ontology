"""ApiToolImported 事件消费（缺口②：接口库导入 → ontology 目录收编）

ai 接口库 import_tool/reimport_tool 事务内发布 ApiToolImported；本监听器
经 ai inner 拉取 OpenAPI 导入来源，确保 apiService 目录资产存在并幂等
收编集合/端点（skip_existing 重放安全）。结构照 hermes/listeners/setup.py
范式：消费者组 + xreadgroup 循环；坏消息与处理异常均吞掉 ack 不重试
——收编幂等、事件可丢，任意后续导入事件都会补齐目录。
"""

import asyncio
import json
import logging
from typing import Any

from framework.cache.redis_util import RedisUtil
from framework.events.base import EventStream

_logger = logging.getLogger(__name__)

# 消费者组名称（ontology 域专用组：与 hermes 凭证组互不影响消费位点）
CONSUMER_GROUP = "ontology_api_tool_group"
CONSUMER_NAME = "ontology_consumer"

_running = False
_listen_task: asyncio.Task | None = None


async def ensure_api_service(session, source: dict[str, Any]) -> str:
    """apiService 按 FQN（=工具 code）不存在则建：OpenAPI 连接指向导入 URL。

    目录面只登记元数据（URL 指向）；凭证双轨——执行凭证在 ai 接口库，
    ontology 采集连接不落密文。
    """
    from framework.clients.metadata_ingestion_client import (
        get_metadata_ingestion_client,
    )
    from framework.entity.registry import get_entity_spec
    from framework.entity.repository import EntityRepository

    code = str(source.get("code") or "")
    existing = await EntityRepository(get_entity_spec("apiService")).get_by_fqn(
        session, code
    )
    if existing is not None:
        return existing.fully_qualified_name or code
    service = await get_metadata_ingestion_client().service_create(
        session,
        service_type="apiService",
        body={
            "name": code,
            "displayName": source.get("name") or code,
            "description": f"由 ai 接口库工具 {code} 收编（ApiToolImported 事件）",
            "serviceType": "OpenAPI",
            "connection": {
                "config": {
                    "type": "OpenAPI",
                    "openAPISchemaConnection": {
                        "openAPISchemaURL": source.get("url")
                    },
                }
            },
        },
    )
    return service.fully_qualified_name or code


async def handle_api_tool_imported(message: dict[str, Any]) -> None:
    """收编主链：拉规格 → 确保 apiService → 幂等收编集合/端点 → 提交。"""
    from framework.database.dependencies import get_listener_session
    from framework.tenant.context import TenantContext
    from framework.clients.metadata_ingestion_client import (
        get_metadata_ingestion_client,
    )
    from ontology.services.integration.ai_tool_source import fetch_api_tool_openapi

    try:
        data = json.loads(message.get("data", "{}"))
        tenant_id = data.get("tenant_id")
        tool_id = data.get("tool_id")

        if not tenant_id or not tool_id:
            _logger.warning("ApiToolImported 事件缺少 tenant_id/tool_id: %s", data)
            return

        TenantContext.set_tenant_id(tenant_id)
        source = await fetch_api_tool_openapi(tenant_id, tool_id)
        schema_text = source.get("schema")
        if not schema_text:
            _logger.warning("ApiToolImported 工具无可收编规格: %s", source.get("code"))
            return

        async with get_listener_session() as session:
            service_fqn = await ensure_api_service(session, source)
            result = await get_metadata_ingestion_client().ingest_openapi(
                session, service_fqn=service_fqn, content=str(schema_text)
            )
            await session.commit()
        _logger.info(
            "ApiToolImported 收编完成: tool=%s service=%s collections=%s(+%s skipped) endpoints=%s(+%s skipped)",
            tool_id,
            service_fqn,
            result["collections"],
            result["skipped_collections"],
            result["endpoints"],
            result["skipped_endpoints"],
        )
    except Exception:
        _logger.exception("处理 ApiToolImported 失败（放弃不重试）")


# Stream 和处理器映射
STREAM_HANDLERS = [
    (EventStream.API_TOOL_IMPORTED, handle_api_tool_imported),
]


async def setup_api_tool_imported_listener() -> None:
    """注册事件监听器：创建消费者组并启动监听任务。"""
    global _running, _listen_task

    # 创建消费者组（已存在时 BUSYGROUP，幂等跳过）
    for stream_name, _ in STREAM_HANDLERS:
        try:
            await RedisUtil.xgroup_create(
                stream_name,
                CONSUMER_GROUP,
                id="0",
                mkstream=True,
            )
            _logger.info(f"创建消费者组: {stream_name} -> {CONSUMER_GROUP}")
        except Exception as e:
            _logger.debug(f"消费者组已存在或创建失败: {stream_name} -> {e}")

    _running = True
    _listen_task = asyncio.create_task(_listen_events())
    _logger.info("ontology ApiToolImported 事件监听器注册完成")


async def cleanup_api_tool_imported_listener() -> None:
    """取消事件监听器。"""
    global _running, _listen_task

    _running = False
    if _listen_task:
        _listen_task.cancel()
        try:
            await _listen_task
        except asyncio.CancelledError:
            pass
        _listen_task = None
    _logger.info("ontology ApiToolImported 事件监听器清理完成")


async def _listen_events() -> None:
    """监听事件循环：xreadgroup 阻塞读取并分发给处理器。"""
    streams = {stream_name: ">" for stream_name, _ in STREAM_HANDLERS}
    handler_map = {stream_name: handler for stream_name, handler in STREAM_HANDLERS}

    error_backoff = 1.0  # 读流断连退避：Redis 停机窗口避免每秒刷错误（同框架消费骨架）
    while _running:
        try:
            messages = await RedisUtil.xreadgroup(
                groupname=CONSUMER_GROUP,
                consumername=CONSUMER_NAME,
                streams=streams,
                count=10,
                block=1000,  # 阻塞 1 秒
            )
            error_backoff = 1.0  # 读流成功（含空返回）即复位退避

            if not messages:
                continue

            for stream_name, stream_messages in messages:
                handler = handler_map.get(stream_name)
                if not handler:
                    continue

                for message_id, message_data in stream_messages:
                    await handler(message_data)
                    await RedisUtil.xack(stream_name, CONSUMER_GROUP, message_id)

        except asyncio.CancelledError:
            _logger.info("事件监听任务被取消")
            break
        except Exception as e:
            _logger.exception(f"事件监听错误: {e}")
            await asyncio.sleep(error_backoff)
            error_backoff = min(error_backoff * 2, 30.0)
