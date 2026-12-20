"""usage 数据面服务（INGESTION 缺失项补齐批 C）

vendor usage 管线写面（UsageWorkflow bulkSink/stage 消费）：
- POST /usage/table/{id}：payload.usageHistory 按日期覆盖写（复跑幂等）+
  30 天剪枝，usageSummary 从 history 滚动计算（对齐 vendor UsageDetails：
  daily/weekly(7 天)/monthly(30 天) Stats）
- POST /usage/compute.percentile/{entityType}/{date}：当日计数排名写
  percentileRank（更低计数实体数/总数×100）
- GET /users/name/{fqn}：iam 用户按 username 匹配，响应满足 vendor User
  模型解析（extra=forbid，id/name/email 必填、不得带 type 键）；404 时
  vendor get_by_name(nullable) 降级 users=None+usedBy=[username]

设计明确批 C 不新建表：usage 数据全部落资产 payload。
"""

import datetime as _dt
import re
import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.clients.iam_client import get_iam_client
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.services.entity.entity_repository import EntityRepository

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# usageHistory 保留窗口（OM Java usage 30 天滚动）
USAGE_HISTORY_MAX_DAYS = 30
# 租户用户快照 TTL：usage bulkSink 逐 query 解析用户，无缓存时每次
# get_tenant_user_ids+get_users_batch 全量拉取（O(查询数×用户数) 轮次）
_TENANT_USERS_TTL_SECONDS = 60


def _validate_date(date: str) -> _dt.date:
    if not isinstance(date, str) or not _DATE_PATTERN.match(date):
        raise EntityValidationError(f"date 须为 YYYY-MM-DD 格式: {date!r}")
    return _dt.date.fromisoformat(date)


def _stats(count: int, percentile_rank: float | None = None) -> dict:
    return {"count": count, "percentileRank": percentile_rank}


def _sum_window(history: list[dict], end: _dt.date, days: int) -> int:
    start = end - _dt.timedelta(days=days - 1)
    return sum(
        int(entry.get("count") or 0)
        for entry in history
        if isinstance(entry.get("date"), str)
        and start <= _dt.date.fromisoformat(entry["date"]) <= end
    )


def _build_usage_summary(history: list[dict], date: _dt.date) -> dict:
    return {
        "dailyStats": _stats(_sum_window(history, date, 1)),
        "weeklyStats": _stats(_sum_window(history, date, 7)),
        "monthlyStats": _stats(_sum_window(history, date, USAGE_HISTORY_MAX_DAYS)),
        "date": date.isoformat(),
    }


class UsageService:
    """usage 管线写面（payload 内嵌，禁绕过引擎直改）"""

    def __init__(self):
        self._users_cache: dict[str, tuple[float, list]] = {}

    async def publish_table_usage(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        table_id: str,
        *,
        date: str,
        count: int,
    ) -> dict:
        """表使用计数上报：usageHistory 按日期覆盖 + 剪枝 + usageSummary 计算"""
        usage_date = _validate_date(date)
        if not isinstance(count, int) or count < 0:
            raise EntityValidationError(f"count 须为非负整数: {count!r}")
        entity = await repository.require_by_id(session, table_id)
        payload = dict(entity.payload or {})
        history = [
            entry
            for entry in (payload.get("usageHistory") or [])
            if isinstance(entry, dict) and entry.get("date") != date
        ]
        history.append({"date": date, "count": count})
        history.sort(key=lambda entry: entry["date"])
        payload["usageHistory"] = history[-USAGE_HISTORY_MAX_DAYS:]
        payload["usageSummary"] = _build_usage_summary(payload["usageHistory"], usage_date)
        await repository.update_entity(session, entity.id, payload=payload)
        return payload["usageSummary"]

    async def compute_percentile(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        *,
        date: str,
    ) -> int:
        """当日使用计数排名：percentileRank = 更低计数实体数/参与实体总数×100

        参与面=该实体类型下当日有 usageHistory 记录的非删除实体；仅写
        dailyStats.percentileRank（对齐 OM Java usage percentile 作业）。
        """
        usage_date = _validate_date(date)
        rows = (await session.execute(select(repository.model).where(repository.model.deleted.is_(False)))).scalars().all()
        counts: list[tuple[object, int]] = []
        for entity in rows:
            for entry in (entity.payload or {}).get("usageHistory") or []:
                if isinstance(entry, dict) and entry.get("date") == usage_date.isoformat():
                    counts.append((entity, int(entry.get("count") or 0)))
                    break
        if not counts:
            return 0
        total = len(counts)
        for entity, count in counts:
            rank = sum(1 for _, other in counts if other < count) / total * 100
            payload = dict(entity.payload or {})
            summary = dict(payload.get("usageSummary") or {})
            summary["dailyStats"] = _stats(
                int((summary.get("dailyStats") or {}).get("count") or count), round(rank, 2)
            )
            if not summary.get("date"):
                summary["date"] = usage_date.isoformat()
            payload["usageSummary"] = summary
            await repository.update_entity(session, entity.id, payload=payload)
        return total

    async def get_user_by_name(self, session: AsyncSession, fqn: str) -> dict:
        """按 username 解析 iam 用户，响应满足 vendor User 模型解析

        OM 用户 fqn 即 username（get_entity_reference(User, fqn=username)）。
        """
        user = await self._find_iam_user(session, fqn)
        if user is None:
            raise EntityNotFoundError(f"用户不存在: {fqn}")
        return {
            "id": user.id,
            "name": user.username,
            "fullyQualifiedName": user.username,
            "displayName": user.nickname or user.username,
            "email": user.email,
            "deleted": False,
        }

    async def resolve_user_refs(
        self, session: AsyncSession, usernames: list[str]
    ) -> list[dict]:
        """用户名列表 → EntityReference 引用列表（未命中的直接丢弃）

        stage 侧已做过 users/usedBy 拆分（未匹配用户在 usedBy），此处仅归一
        引用形状供 vendor Query 实体模型（users: list[EntityReference]）解析。
        """
        matched = await self._match_iam_users(session, usernames or [])
        return [
            {"id": user.id, "type": "user", "fullyQualifiedName": user.username}
            for user in matched
        ]

    async def _match_iam_users(self, session: AsyncSession, usernames: list[str]):
        wanted = {str(name) for name in usernames if name}
        if not wanted:
            return []
        users = await self._tenant_users(session)
        return [user for user in users if user.username in wanted]

    async def _find_iam_user(self, session: AsyncSession, username: str):
        users = await self._tenant_users(session)
        for user in users:
            if user.username == username:
                return user
        return None

    async def _tenant_users(self, session: AsyncSession):
        tenant_id = TenantContext.get_tenant_id()
        cached = self._users_cache.get(tenant_id)
        if cached and time.monotonic() - cached[0] < _TENANT_USERS_TTL_SECONDS:
            return cached[1]
        client = get_iam_client()
        user_ids = await client.get_tenant_user_ids(session, tenant_id)
        users = await client.get_users_batch(session, user_ids)
        self._users_cache[tenant_id] = (time.monotonic(), users)
        return users


usage_service = UsageService()
