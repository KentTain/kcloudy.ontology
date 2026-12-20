"""术语关系类型注册表服务（C14 · OM 对等补齐，design D2）

- 种子 12 类系统关系（provider=system、systemDefined）惰性物化，
  其余租户首次访问注册表时惰性物化（ON CONFLICT DO NOTHING 幂等）；
- 系统行 display_name 以 SEED_RELATION_TYPE_ROWS 为唯一真源，物化时同步偏离文案；
- 租户可创建 provider=user 自定义类型；删除仅限未使用且非 systemDefined；
- `add_relation` 校验经 `is_registered`（表驱动 + 系统 12 类兜底，向后兼容）。
"""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.models.entity_relation import EntityRelationEdge
from ontology.models.glossary import (
    SEED_RELATION_TYPE_ROWS,
    SYSTEM_RELATION_TYPE_CODES,
    TermRelationType,
)

# 术语关系边类别（与 term_relation_service.EDGE_RELATION 同值；
# 本地声明避免与该校验方模块循环 import）
EDGE_RELATION = "termRelation"

# characteristics 首期仅支持的键
_CHARACTERISTIC_KEYS = {"symmetric"}

_MAX_CODE_LENGTH = 64
_MAX_DISPLAY_NAME_LENGTH = 128


def relation_type_to_dict(row: TermRelationType, *, usage_count: int = 0) -> dict:
    """注册表行出站契约（camelCase，对齐 OM relationshipTypes 形态）"""
    return {
        "id": row.id,
        "code": row.code,
        "displayName": row.display_name,
        "description": row.description,
        "inverse": row.inverse_code,
        "rdfPredicate": row.rdf_predicate,
        "characteristics": row.characteristics or {},
        "provider": row.provider,
        "systemDefined": row.system_defined,
        "usageCount": usage_count,
    }


class TermRelationTypeService:
    """术语关系类型注册表：列表（含用量）/创建/删除/校验"""

    async def ensure_system_types(self, session: AsyncSession) -> None:
        """惰性物化系统 12 类种子（非默认租户首次访问；幂等、并发安全）。

        系统行 display_name 以 SEED_RELATION_TYPE_ROWS 为唯一真源：
        物化缺失行的同时，把偏离种子的存量系统行同步回种子文案
        （如内置类型展示名英文→中文），自定义行不受影响。
        """
        tenant_id = TenantContext.get_tenant_id()
        if not tenant_id:
            return
        seed_map = {seed["code"]: seed for seed in SEED_RELATION_TYPE_ROWS}
        rows = (
            (
                await session.execute(
                    select(TermRelationType).where(
                        TermRelationType.code.in_(SYSTEM_RELATION_TYPE_CODES),
                        TermRelationType.tenant_id == tenant_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        existing = {row.code for row in rows}
        missing = [seed for code, seed in seed_map.items() if code not in existing]
        if missing:
            statement = pg_insert(TermRelationType).values(
                [
                    {
                        **seed,
                        "provider": "system",
                        "system_defined": True,
                        "tenant_id": tenant_id,
                    }
                    for seed in missing
                ]
            )
            # ON CONFLICT DO NOTHING：并发物化/迁移种子已写入时不报错
            statement = statement.on_conflict_do_nothing(
                constraint="uq_om_term_relation_type_tenant_code"
            )
            await session.execute(statement)
        # 展示名偏离种子（历史英文文案）的系统行回同步：行数≤种子数，
        # 直接改 ORM 行属性走单元工作 flush——ORM bulk UPDATE executemany
        # 在带额外 WHERE 时要求 params 携带主键（bupq/synchronize 两条限制），绕开
        for row in rows:
            seed = seed_map.get(row.code)
            if seed is not None and row.display_name != seed["display_name"]:
                row.display_name = seed["display_name"]

    async def list_types(self, session: AsyncSession) -> list[dict]:
        """注册表列表（含用量计数）：先物化种子，再 join 边表统计"""
        await self.ensure_system_types(session)
        rows = (
            (
                await session.execute(
                    select(TermRelationType).order_by(
                        TermRelationType.provider.desc(), TermRelationType.code.asc()
                    )
                )
            )
            .scalars()
            .all()
        )
        usage = await self._usage_by_code(session)
        return [
            relation_type_to_dict(row, usage_count=usage.get(row.code, 0))
            for row in rows
        ]

    async def _usage_by_code(self, session: AsyncSession) -> dict[str, int]:
        """按 relationType 统计 termRelation 边用量"""
        query = (
            select(
                EntityRelationEdge.edge_json["relationType"].astext.label("relation_type"),
                func.count().label("count"),
            )
            .where(EntityRelationEdge.relation == EDGE_RELATION)
            .group_by("relation_type")
        )
        result = await session.execute(query)
        return {relation_type: int(count) for relation_type, count in result.all()}

    async def create_type(
        self, session: AsyncSession, *, code: str, display_name: str, description: str | None = None,
        inverse: str | None = None, rdf_predicate: str | None = None,
        characteristics: dict | None = None,
    ) -> TermRelationType:
        """创建租户自定义类型（provider=user）

        Raises:
            EntityValidationError: code/displayName 缺失或 characteristics 键非法（400）
            EntityConflictError: 同租户 code 已存在（409）
        """
        code = (code or "").strip()
        display_name = (display_name or "").strip()
        if not code or len(code) > _MAX_CODE_LENGTH:
            raise EntityValidationError(f"code 必填且长度 ≤ {_MAX_CODE_LENGTH}")
        if not display_name or len(display_name) > _MAX_DISPLAY_NAME_LENGTH:
            raise EntityValidationError(f"displayName 必填且长度 ≤ {_MAX_DISPLAY_NAME_LENGTH}")
        traits = characteristics or {}
        unknown_keys = set(traits) - _CHARACTERISTIC_KEYS
        if unknown_keys:
            raise EntityValidationError(
                f"characteristics 仅支持 {sorted(_CHARACTERISTIC_KEYS)}，未知键: {sorted(unknown_keys)}"
            )

        existing = await session.scalar(select(TermRelationType).where(TermRelationType.code == code))
        if existing is not None:
            raise EntityConflictError(
                f"关系类型已存在: {code}"
                + ("（内置类型不可覆盖）" if existing.system_defined else "")
            )

        row = TermRelationType(
            code=code,
            display_name=display_name,
            description=description,
            inverse_code=inverse,
            rdf_predicate=rdf_predicate,
            characteristics=traits,
            provider="user",
            system_defined=False,
            tenant_id=TenantContext.get_tenant_id(),
        )
        session.add(row)
        await session.flush([row])
        return row

    async def delete_type(self, session: AsyncSession, code: str) -> None:
        """删除自定义类型（systemDefined 400；被使用 409）

        Raises:
            EntityNotFoundError: 类型不存在（404）
            EntityValidationError: 内置类型不可删（400）
            EntityConflictError: 仍被关系边引用（409）
        """
        row = await session.scalar(select(TermRelationType).where(TermRelationType.code == code))
        if row is None:
            raise EntityNotFoundError(f"关系类型不存在: {code}")
        if row.system_defined:
            raise EntityValidationError(f"内置关系类型不可删除: {code}")
        usage = await self._usage_by_code(session)
        if usage.get(code, 0) > 0:
            raise EntityConflictError(
                f"关系类型仍被 {usage[code]} 条关系引用，禁止删除: {code}"
            )
        await session.delete(row)
        await session.flush()

    async def is_registered(self, session: AsyncSession, code: str) -> bool:
        """relationType 校验：注册表行存在，或系统 12 类种子兜底（种子未物化
        租户的向后兼容——旧硬编码类在任何租户始终合法）"""
        row = await session.scalar(
            select(TermRelationType.id).where(TermRelationType.code == code)
        )
        if row is not None:
            return True
        return code in SYSTEM_RELATION_TYPE_CODES

    async def registered_codes(self, session: AsyncSession) -> set[str]:
        """全量合法 code 集（本体包导入校验用）：注册表 ∪ 系统 12 类"""
        codes = set(
            (await session.execute(select(TermRelationType.code))).scalars().all()
        )
        return codes | set(SYSTEM_RELATION_TYPE_CODES)


term_relation_type_service = TermRelationTypeService()
