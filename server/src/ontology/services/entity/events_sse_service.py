"""实体变更事件 SSE（消费 ontology_entity_changed_events Redis Stream）

契约（specs/ontology-quality-insights）：
- 事件含实体类型/id/FQN/变更类型/版本，秒级推送
- 支持按实体类型与变更类型过滤；断线重连按 Last-Event-ID 续读
"""

import asyncio
import json
from collections.abc import AsyncGenerator

from loguru import logger

from framework.cache.redis_util import RedisUtil
from framework.events.base import EventStream

_logger = logger.bind(name=__name__)

STREAM = "ontology_entity_changed_events"
POLL_INTERVAL_SECONDS = 2.0
HEARTBEAT = ": keep-alive\n\n"


def _event_to_frame(event_id: str, data_json: str) -> str:
    return f"id: {event_id}\nevent: entity.changed\ndata: {data_json}\n\n"


async def stream_entity_events(
    *,
    last_id: str = "0",
    entity_type_filter: str | None = None,
    change_type_filter: str | None = None,
    tenant_id: str | None = None,
    max_events: int | None = None,
) -> AsyncGenerator[str, None]:
    """SSE 帧生成器：轮询 Redis Stream；过滤在读取侧应用。

    tenant_id 提供时执行租户隔离（仅推该租户事件）；max_events 供测试截断。
    """
    cursor = last_id
    emitted = 0
    while max_events is None or emitted < max_events:
        try:
            raw = await RedisUtil.xread({STREAM: cursor}, count=50)
            # redis-py 形态：[(stream, [(id, {fields}), ...]), ...]
            messages = [item for _stream, batch in raw for item in batch]
        except Exception as error:  # noqa: BLE001 Redis 不可用：输出注释帧并退避
            _logger.warning(f"SSE 事件流读取失败: {error}")
            yield HEARTBEAT
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
            continue

        if not messages:
            yield HEARTBEAT
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
            continue

        for message_id, fields in messages:
            cursor = message_id
            try:
                data = json.loads(fields.get("data", "{}"))
            except json.JSONDecodeError:
                continue
            if tenant_id and data.get("tenant_id") != tenant_id:
                continue
            if entity_type_filter and data.get("entity_type") != entity_type_filter:
                continue
            if change_type_filter and data.get("change_type") != change_type_filter:
                continue
            yield _event_to_frame(message_id, json.dumps(data, ensure_ascii=False))
            emitted += 1
            if max_events is not None and emitted >= max_events:
                return

        await asyncio.sleep(POLL_INTERVAL_SECONDS)


def _event_passes_filters(
    data: dict,
    *,
    tenant_id: str | None,
    entity_type_filter: str | None,
    change_type_filter: str | None,
) -> bool:
    if tenant_id and data.get("tenant_id") != tenant_id:
        return False
    if entity_type_filter and data.get("entity_type") != entity_type_filter:
        return False
    if change_type_filter and data.get("change_type") != change_type_filter:
        return False
    return True


async def read_entity_events(
    *,
    limit: int = 10,
    after: str | None = None,
    before: str | None = None,
    entity_type_filter: str | None = None,
    change_type_filter: str | None = None,
    tenant_id: str | None = None,
) -> list[dict]:
    """变更事件轮询（与 SSE 同源同过滤语义）

    after 游标向后翻页（不含 after），before 游标向前翻页（不含 before），
    返回按流内先后升序；无游标时从流头读取。
    """
    client = RedisUtil.get_client()
    if before is not None:
        # redis-py 排他端点用 "(" 前缀
        raw = await client.xrevrange(STREAM, max=f"({before}", count=limit * 5)
        messages = [(mid, fields) for mid, fields in raw]
        messages.reverse()  # 转升序
    else:
        min_id = f"({after}" if after is not None else "-"
        raw = await client.xrange(STREAM, min=min_id, max="+", count=limit * 5)
        messages = [(mid, fields) for mid, fields in raw]

    events = []
    for message_id, fields in messages:
        try:
            data = json.loads(fields.get("data", "{}"))
        except json.JSONDecodeError:
            continue
        if not _event_passes_filters(
            data,
            tenant_id=tenant_id,
            entity_type_filter=entity_type_filter,
            change_type_filter=change_type_filter,
        ):
            continue
        events.append({"id": message_id, **data})
        if len(events) >= limit:
            break
    return events
