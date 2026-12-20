"""usage 数据面端点（INGESTION 缺失项补齐批 C）

vendor usage 管线（UsageWorkflow bulkSink/stage）消费的 OM 原生写面：
- POST /usage/table/{table_id}（UsageRequest{date,count}，响应不解析）
- POST /usage/compute.percentile/{entityType}/{date}
- GET /users/name/{fqn:path}（vendor get_by_name(User) 404+nullable 降级语义）

挂载次序约束：先于资产工厂路由注册（贪婪 GET /name/{fqn:path} 会吞子路径），
随数据面控制器同层挂载于 /ontology/api/v1。
"""

from fastapi import APIRouter, Body, Depends
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityNotFoundError, EntitySpecNotFoundError
from ontology.entities import ASSET_SPECS
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.registry import get_entity_spec
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.usage_service import usage_service

router = APIRouter()

_table_repository = EntityRepository(ASSET_SPECS["table"])


@router.post("/usage/table/{table_id}", response_class=ORJSONResponse)
async def publish_table_usage(
    table_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """表使用计数上报（vendor MetadataUsageSink publish_table_usage）"""
    summary = await _run(
        lambda: usage_service.publish_table_usage(
            session,
            _table_repository,
            table_id,
            date=body.get("date"),
            count=body.get("count"),
        )
    )
    return summary


@router.post("/usage/compute.percentile/{entityType}/{date}", response_class=ORJSONResponse)
async def compute_usage_percentile(
    entityType: str,
    date: str,
    session: AsyncSession = Depends(get_db_session),
):
    """当日使用计数排名（OM Java usage percentile 作业端点对齐）"""
    try:
        spec = get_entity_spec(entityType)
    except EntitySpecNotFoundError:
        raise EntityNotFoundError(f"实体类型未注册: {entityType}") from None
    updated = await _run(
        lambda: usage_service.compute_percentile(
            session, EntityRepository(spec), date=date
        )
    )
    return {"updated": updated, "date": date, "entityType": entityType}


@router.get("/users/name/{fqn:path}", response_class=ORJSONResponse)
async def get_user_by_name(
    fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    """按 username 取用户（vendor get_entity_reference(User, fqn) 消费面）"""
    user = await _run(lambda: usage_service.get_user_by_name(session, fqn))
    return user
