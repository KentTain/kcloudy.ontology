"""指标自定义单位服务（design.md D7：GET/POST /metrics/customUnits）

自定义单位是独立可枚举资源（无版本/FQN 语义），不入引擎注册表；
指标 unitOfMeasurement 引用经此处校验（引用名必须已登记）。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.models.metric import OmCustomUnit


class CustomUnitService:
    """自定义单位：租户内枚举与创建（名称唯一）"""

    async def list_units(self, session: AsyncSession) -> list[OmCustomUnit]:
        query = select(OmCustomUnit).order_by(OmCustomUnit.name)
        result = await session.execute(query)
        return list(result.scalars().all())

    async def create_unit(self, session: AsyncSession, body: dict) -> OmCustomUnit:
        name = (body.get("name") or "").strip()
        existing = await self.get_unit(session, name)
        if existing is not None:
            raise EntityConflictError(f"自定义单位已存在: {name}")
        unit = OmCustomUnit(
            name=name,
            display_name=body.get("displayName"),
            description=body.get("description"),
            payload=body.get("payload") or {},
            tenant_id=TenantContext.get_tenant_id(),
        )
        session.add(unit)
        await session.flush([unit])
        return unit

    async def get_unit(self, session: AsyncSession, name: str) -> OmCustomUnit | None:
        query = select(OmCustomUnit).where(OmCustomUnit.name == name)
        result = await session.execute(query)
        return result.scalars().first()

    async def require_unit(self, session: AsyncSession, name: str) -> OmCustomUnit:
        unit = await self.get_unit(session, name)
        if unit is None:
            raise EntityNotFoundError(f"自定义单位不存在: {name}")
        return unit

    @staticmethod
    def to_dict(unit: OmCustomUnit) -> dict:
        return {
            "name": unit.name,
            "displayName": unit.display_name,
            "description": unit.description,
        }


custom_unit_service = CustomUnitService()
