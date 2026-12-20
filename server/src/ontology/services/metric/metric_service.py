"""metric 治理域服务（创建校验；CRUD 其余走引擎通用路径）"""

from sqlalchemy.ext.asyncio import AsyncSession

from ontology.entities import METRIC_SPEC
from ontology.models.metric import MetricEntity
from ontology.schemas.metric.metric import MetricCreate
from ontology.services.metric.custom_unit_service import custom_unit_service
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.metric.metric_asset_service import metric_asset_service

# assets 为边表出站字段（appliedTo），永不落 payload
_PAYLOAD_EXCLUDED_KEYS = ("name", "fullyQualifiedName", "assets")


class MetricService:
    """指标业务：Schema 校验后按引擎通用创建（FQN = name）"""

    def __init__(self) -> None:
        self.repository: EntityRepository[MetricEntity] = EntityRepository(METRIC_SPEC)

    async def create_metric(self, session: AsyncSession, body: dict) -> MetricEntity:
        schema = MetricCreate(**body)
        payload, assets = await self._build_payload(session, body)
        metric = await self.repository.create(session, name=schema.name, payload=payload)
        await metric_asset_service.apply_assets_mirror(session, metric, assets)
        return metric

    async def update_metric(
        self, session: AsyncSession, body: dict, existing: MetricEntity
    ) -> MetricEntity:
        """OM PUT 全量更新（工厂 update_handler）+ assets 镜像重删语义"""
        payload, assets = await self._build_payload(session, body)
        entity = await self.repository.update_entity(session, existing.id, payload=payload)
        await metric_asset_service.apply_assets_mirror(session, entity, assets)
        return entity

    async def _build_payload(self, session: AsyncSession, body: dict) -> tuple[dict, list | None]:
        payload = {k: v for k, v in body.items() if k not in _PAYLOAD_EXCLUDED_KEYS}
        unit_name = payload.get("unitOfMeasurement")
        if unit_name:
            # unitOfMeasurement 引用校验：必须引用已登记的自定义单位
            await custom_unit_service.require_unit(session, str(unit_name))
            payload["unitOfMeasurement"] = {"type": "customUnit", "name": str(unit_name)}
        return payload, body.get("assets")


metric_service = MetricService()
