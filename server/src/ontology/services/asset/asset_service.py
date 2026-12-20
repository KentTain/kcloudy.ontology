"""资产实体族服务（FQN 层级链派生：父容器必须存在）"""

import hashlib

from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from framework.entity.registry import iter_entity_specs
from ontology.entities import ASSET_SPECS, ASSET_V2_SPECS
from ontology.entities.asset import ASSET_PARENT_FIELD
from ontology.registry import get_spec_by_collection
from ontology.schemas.asset.assets import AssetCreate
from ontology.schemas.asset.assets_v2 import V2_ASSET_CREATE_SCHEMAS
from ontology.services.entity.entity_repository import EntityRepository

# query 实体 payload 白名单（vendor Query 模型 extra=forbid——stage 的
# CreateQueryRequest 混入 dialect 等 Create 请求专属键，入库须剥除，否则
# 后续 GET /queries/name/{md5} 的 Query(**resp) 解析必炸）
QUERY_PAYLOAD_KEYS = frozenset(
    {
        "query",
        "queryType",
        "excludeUsage",
        "checksum",
        "queryDate",
        "duration",
        "users",
        "usedBy",
        "queryUsedIn",
        "triggeredBy",
        "processedLineage",
        "service",
        "domains",
        "displayName",
        "description",
        "owners",
        "tags",
        "followers",
        "votes",
        "entityStatus",
    }
)

# 资产类型 -> 父容器集合路径 与 payload 父引用字段（OM 原名 camelCase）
ASSET_PARENT_COLLECTION: dict[str, str] = {
    "database": "databaseServices",
    "databaseSchema": "databases",
    "table": "databaseSchemas",
    "dashboard": "dashboardServices",
    "apiCollection": "apiServices",
    "apiEndpoint": "apiCollections",
    # v2 九类
    "topic": "messagingServices",
    "pipeline": "pipelineServices",
    "mlmodel": "mlmodelServices",
    "container": "storageServices",
    "storedProcedure": "databaseSchemas",
    "dashboardDataModel": "dashboardServices",
    "chart": "dashboardServices",
}

# P3-B Drive 族：父引用类型白名单（非法父类型 400）、候选集合与父引用 payload 键
# （directory 挂 driveService 根或上级 directory；file/spreadsheet 挂 directory；
#   worksheet 挂 spreadsheet。跨类型挂载防呆，v2 原状不校验跨类型父子）
DRIVE_ALLOWED_PARENT_TYPES: dict[str, frozenset[str]] = {
    "directory": frozenset({"driveService", "directory"}),
    "file": frozenset({"directory"}),
    "spreadsheet": frozenset({"directory"}),
    "worksheet": frozenset({"spreadsheet"}),
}

DRIVE_PARENT_COLLECTIONS: dict[str, str] = {
    "driveService": "driveServices",
    "directory": "directories",
    "file": "files",
    "spreadsheet": "spreadsheets",
    "worksheet": "worksheets",
}

DRIVE_PARENT_FIELD: dict[str, dict[str, str]] = {
    "directory": {"driveService": "service", "directory": "parent"},
    "file": {"directory": "directory"},
    "spreadsheet": {"directory": "directory"},
    "worksheet": {"spreadsheet": "spreadsheet"},
}


# 父引用请求体键映射已迁声明侧（entities/asset.py），工厂按 spec.parent_field 读取



def _mi_service_specs():
    """mi 服务族 spec（owner=meta 且非管线；服务迭代语义与原 SERVICE_SPECS 等价）"""
    return (
        spec
        for spec in iter_entity_specs(owner="meta")
        if spec.entity_type != "ingestionPipeline"
    )

class AssetService:
    """六类数据资产通用业务：FQN = 父容器 FQN.name；父不存在/已软删即 4xx"""

    def __init__(self) -> None:
        self._repositories = {
            entity_type: EntityRepository(spec)
            for entity_type, spec in ASSET_SPECS.items()
        }
        self._v2_repositories = {
            entity_type: EntityRepository(spec)
            for entity_type, spec in ASSET_V2_SPECS.items()
        }

    def repository_for(self, entity_type: str) -> EntityRepository:
        return self._repositories[entity_type]

    def v2_repository_for(self, entity_type: str) -> EntityRepository:
        return self._v2_repositories[entity_type]

    async def create_asset(self, entity_type: str, session: AsyncSession, body: dict):
        schema = AssetCreate(**body)
        parent = await self._find_parent(session, entity_type, schema.parent)
        payload = {
            k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName", "parent")
        }
        payload[ASSET_PARENT_FIELD[entity_type]] = {
            "fullyQualifiedName": parent.fully_qualified_name,
        }
        return await self.repository_for(entity_type).create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=f"{parent.fully_qualified_name}.{schema.name}",
        )

    async def create_asset_v2(self, entity_type: str, session: AsyncSession, body: dict):
        """v2 资产创建：schema 校验（工厂已校验，此处兜底直调）+ 父容器派生

        query 无父容器，name 缺省由 query 文本哈希派生；searchIndex 因
        searchService 未建模按宽匹配在全部服务集合中解析父容器。
        """
        schema = V2_ASSET_CREATE_SCHEMAS[entity_type](**body)
        payload = {
            k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName", "parent")
        }

        if entity_type in DRIVE_ALLOWED_PARENT_TYPES:
            parent_row, parent_type = await self._find_drive_parent(session, entity_type, schema.parent)
            payload[DRIVE_PARENT_FIELD[entity_type][parent_type]] = {
                "fullyQualifiedName": parent_row.fully_qualified_name,
            }
            return await self.v2_repository_for(entity_type).create(
                session,
                name=schema.name,
                payload=payload,
                fully_qualified_name=f"{parent_row.fully_qualified_name}.{schema.name}",
            )

        if entity_type == "query":
            # OM 约定（vendor _get_query_hash）：query name=md5(掩码后 query 文本)，
            # name 缺省取同值；fqn={service.fqn}.{md5} 对齐上游 QueryRepository
            # （裸 hash 形状让 publish_query_cost 的
            # GET /queries/name/{service}.{hash} 恒 404，cost 全量静默丢失）
            name = schema.name or hashlib.md5(schema.query.encode()).hexdigest()
            payload = await self.normalize_query_payload(session, payload)
            service_ref = payload.get("service")
            service_fqn = (
                service_ref.get("fullyQualifiedName") if isinstance(service_ref, dict) else None
            )
            fqn = f"{service_fqn}.{name}" if service_fqn else name
            return await self.v2_repository_for(entity_type).create(
                session, name=name, payload=payload, fully_qualified_name=fqn
            )

        parent_fqn = schema.parent
        if entity_type == "searchIndex":
            parent = await self._find_parent_wide(session, parent_fqn)
        else:
            parent = await self._find_parent(session, entity_type, parent_fqn)
        payload[ASSET_PARENT_FIELD[entity_type]] = {
            "fullyQualifiedName": parent.fully_qualified_name,
        }
        return await self.v2_repository_for(entity_type).create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=f"{parent.fully_qualified_name}.{schema.name}",
        )

    async def _find_drive_parent(self, session: AsyncSession, entity_type: str, parent_fqn: str):
        """Drive 族父解析：白名单集合优先，未命中再全资产/服务域定位判型——
        父存在但类型越界 400（验收 3：file 挂 chart 400），全域无命中 404"""
        candidates: list[tuple[str, str]] = list(DRIVE_PARENT_COLLECTIONS.items())
        candidates.extend(
            (spec.entity_type, spec.collection_path)
            for spec in ASSET_V2_SPECS.values()
            if spec.collection_path not in DRIVE_PARENT_COLLECTIONS.values()
        )
        candidates.extend(
            (spec.entity_type, spec.collection_path)
            for spec in _mi_service_specs()
            if spec.collection_path not in DRIVE_PARENT_COLLECTIONS.values()
        )
        for candidate, collection in candidates:
            row = await EntityRepository(get_spec_by_collection(collection)).get_by_fqn(
                session, parent_fqn
            )
            if row is not None:
                if candidate not in DRIVE_ALLOWED_PARENT_TYPES[entity_type]:
                    raise EntityValidationError(
                        f"{entity_type} 不允许挂载在 {candidate} 之下"
                        f"（允许父类型: {', '.join(sorted(DRIVE_ALLOWED_PARENT_TYPES[entity_type]))}）"
                    )
                return row, candidate
        raise EntityNotFoundError(f"父容器不存在: {parent_fqn}")

    async def _find_parent(self, session: AsyncSession, entity_type: str, parent_fqn: str):
        parent_collection = ASSET_PARENT_COLLECTION[entity_type]
        parent_repository = EntityRepository(get_spec_by_collection(parent_collection))
        parent = await parent_repository.get_by_fqn(session, parent_fqn)
        if parent is None:
            raise EntityNotFoundError(f"父容器不存在: {parent_collection}/{parent_fqn}")
        return parent

    async def _find_parent_wide(self, session: AsyncSession, parent_fqn: str):
        """宽匹配：按 FQN 在全部服务集合中解析父容器（searchService 未建模时用）"""
        for spec in _mi_service_specs():
            parent = await EntityRepository(spec).get_by_fqn(session, parent_fqn)
            if parent is not None:
                return parent
        raise EntityNotFoundError(f"父容器不存在: {parent_fqn}")

    async def normalize_query_payload(self, session: AsyncSession, payload: dict) -> dict:
        """query payload 归一（vendor Query 模型解析契约）

        - service 字符串（stage 传 serviceName）→ 按全服务集合宽匹配解析为
          EntityReference（vendor Query.service 必填）
        - users 字符串列表 → iam 按 username 匹配转 EntityReference，未命中
          丢弃（stage 侧已拆分 usedBy）
        - 白名单外键（dialect 等 Create 请求专属键）剥除
        """
        normalized = {k: v for k, v in payload.items() if k in QUERY_PAYLOAD_KEYS}
        service_ref = normalized.get("service")
        if isinstance(service_ref, str) and service_ref:
            normalized["service"] = await self._resolve_service_ref(session, service_ref)
        users = normalized.get("users")
        if isinstance(users, list) and any(isinstance(item, str) for item in users):
            from ontology.services.entity.usage_service import usage_service

            normalized["users"] = await usage_service.resolve_user_refs(
                session, [item for item in users if isinstance(item, str)]
            )
        return normalized

    async def _resolve_service_ref(self, session: AsyncSession, service_fqn: str) -> dict:
        """服务 FQN → EntityReference 浅引用（vendor Query.service 必填形状）"""
        for spec in _mi_service_specs():
            service = await EntityRepository(spec).get_by_fqn(session, service_fqn)
            if service is not None:
                return {
                    "id": service.id,
                    "type": spec.entity_type,
                    "fullyQualifiedName": service.fully_qualified_name,
                }
        raise EntityNotFoundError(f"服务不存在: {service_fqn}")


asset_service = AssetService()
