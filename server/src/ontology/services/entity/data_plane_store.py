"""数据面独立存储仓库（om_sample_data / om_profile）

引擎级租户过滤由 ORM 自动租户过滤器承担（TenantMixin）；此处只做表级
CRUD/时序查询语义，供数据面端点复用。PipelineRunStore 迁 metadata_ingestion/services/ingestion/pipeline_run_store.py（MI 底座化批 B5）。
"""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.models.entity_data_plane import OmProfile, OmSampleData


class SampleDataStore:
    """样本行数据：每实体（类型+FQN）一份，整体替换"""

    async def get(
        self, session: AsyncSession, entity_type: str, entity_fqn: str
    ) -> OmSampleData | None:
        result = await session.execute(
            select(OmSampleData).where(
                OmSampleData.entity_type == entity_type,
                OmSampleData.entity_fqn == entity_fqn,
            )
        )
        return result.scalars().first()

    async def put(
        self, session: AsyncSession, entity_type: str, entity_fqn: str, rows: dict
    ) -> OmSampleData:
        """upsert 整体替换（OM sampleData 语义），行数由 rows.rows 推导"""
        record = await self.get(session, entity_type, entity_fqn)
        if record is None:
            record = OmSampleData(
                entity_type=entity_type,
                entity_fqn=entity_fqn,
                rows=rows,
                sample_row_count=len(rows.get("rows") or []),
                tenant_id=_tenant_id(),
            )
            session.add(record)
        else:
            record.rows = rows
            record.sample_row_count = len(rows.get("rows") or [])
        await session.flush()
        return record

    async def delete(self, session: AsyncSession, entity_type: str, entity_fqn: str) -> bool:
        result = await session.execute(
            delete(OmSampleData).where(
                OmSampleData.entity_type == entity_type,
                OmSampleData.entity_fqn == entity_fqn,
            )
        )
        return (result.rowcount or 0) > 0


class ProfileStore:
    """画像结果时序：追加写 + latest/时间窗查询"""

    async def add(
        self,
        session: AsyncSession,
        *,
        profile_type: str,
        fqn: str,
        profiled_at: datetime,
        metrics: dict,
        column_name: str | None = None,
    ) -> OmProfile:
        record = OmProfile(
            profile_type=profile_type,
            fqn=fqn,
            column_name=column_name,
            profiled_at=profiled_at,
            metrics=metrics,
            tenant_id=_tenant_id(),
        )
        session.add(record)
        await session.flush()
        return record

    async def latest(
        self,
        session: AsyncSession,
        *,
        profile_type: str,
        fqn: str,
        column_name: str | None = None,
    ) -> OmProfile | None:
        query = (
            select(OmProfile)
            .where(OmProfile.profile_type == profile_type, OmProfile.fqn == fqn)
            .order_by(OmProfile.profiled_at.desc())
            .limit(1)
        )
        if column_name is not None:
            query = query.where(OmProfile.column_name == column_name)
        result = await session.execute(query)
        return result.scalars().first()

    async def list_window(
        self,
        session: AsyncSession,
        *,
        profile_type: str,
        fqn: str,
        column_name: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 100,
    ) -> list[OmProfile]:
        """时间窗查询：start/end 均为闭区间可选项，按画像时间升序"""
        conditions = [OmProfile.profile_type == profile_type, OmProfile.fqn == fqn]
        if column_name is not None:
            conditions.append(OmProfile.column_name == column_name)
        if start is not None:
            conditions.append(OmProfile.profiled_at >= start)
        if end is not None:
            conditions.append(OmProfile.profiled_at <= end)
        result = await session.execute(
            select(OmProfile)
            .where(*conditions)
            .order_by(OmProfile.profiled_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())


def _tenant_id() -> str:
    from framework.tenant.context import TenantContext

    return TenantContext.get_tenant_id()


sample_data_store = SampleDataStore()
profile_store = ProfileStore()
