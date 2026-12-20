"""资产域实体声明：v1 六族分表 + v2 九类共享单表"""

from ontology.entities.capabilities import QUERY_ONLY_BULK_CAPABILITIES
from ontology.entities.list_filters import asset_tree_filter
from ontology.models.asset import (
    ApiCollectionEntity,
    ApiCollectionEntityVersion,
    ApiEndpointEntity,
    ApiEndpointEntityVersion,
    DatabaseEntity,
    DatabaseEntityVersion,
    DatabaseSchemaEntity,
    DatabaseSchemaEntityVersion,
    DashboardEntity,
    DashboardEntityVersion,
    TableEntity,
    TableEntityVersion,
)
from ontology.models.asset import OmAssetEntity, OmAssetEntityVersion
from ontology.registry import ALL_CAPABILITIES, EntitySpec
from ontology.schemas.asset.assets_v2 import V2_ASSET_CREATE_SCHEMAS

# 资产族创建/PUT 承载父引用的请求体键（FQN 层级链派生依赖；MI 底座化批
# A10 自 asset_service 迁入声明侧，工厂按 spec.parent_field 读取）
# query 无父容器豁免（FQN 按 service.fqn 派生，见 payload_normalizer 分支）
ASSET_PARENT_FIELD: dict[str, str] = {
    "database": "service",
    "databaseSchema": "database",
    "table": "databaseSchema",
    "dashboard": "service",
    "apiCollection": "service",
    "apiEndpoint": "apiCollection",
    "topic": "service",
    "pipeline": "service",
    "mlmodel": "service",
    "container": "service",
    "storedProcedure": "databaseSchema",
    "dashboardDataModel": "service",
    "searchIndex": "service",
    "chart": "service",
}


async def _normalize_query_payload(session, payload: dict) -> dict:
    """query 载荷归一声明（vendor Query 模型解析契约）；调用期惰性 import
    避免声明循环（asset_service 反向依赖本包）"""
    from ontology.services.asset.asset_service import asset_service

    return await asset_service.normalize_query_payload(session, payload)


# 资产实体族 v1 分表形态（columns 按 OM 行为内嵌 payload，无独立实体；
# charts 除 dashboard.payload 内嵌读取外自本期起有独立可 CRUD 实体，OM 两者并存）
ASSET_ENTITY_TYPES: tuple[tuple[str, str, type, type, str], ...] = (
    ("database", "databases", DatabaseEntity, DatabaseEntityVersion, "database"),
    (
        "databaseSchema",
        "databaseSchemas",
        DatabaseSchemaEntity,
        DatabaseSchemaEntityVersion,
        "database-schema",
    ),
    ("table", "tables", TableEntity, TableEntityVersion, "table"),
    ("dashboard", "dashboards", DashboardEntity, DashboardEntityVersion, "dashboard"),
    (
        "apiCollection",
        "apiCollections",
        ApiCollectionEntity,
        ApiCollectionEntityVersion,
        "api-collection",
    ),
    (
        "apiEndpoint",
        "apiEndpoints",
        ApiEndpointEntity,
        ApiEndpointEntityVersion,
        "api-endpoint",
    ),
)

ASSET_SPECS: dict[str, EntitySpec] = {
    entity_type: EntitySpec(
        entity_type=entity_type,
        collection_path=collection_path,
        model=model,
        version_model=version_model,
        permission_resource=resource,
        parent_field=ASSET_PARENT_FIELD.get(entity_type),
        list_filter_resolvers=(asset_tree_filter,),
    )
    for entity_type, collection_path, model, version_model, resource in ASSET_ENTITY_TYPES
}


# 资产实体族 v2（D1：九类同构共享 om_asset_entity 单表，entity_type 列隔离）。
# permission_resource "pipeline" 已被摄取管线占用，数据管线登记为 "data-pipeline"
ASSET_V2_ENTITY_TYPES: tuple[tuple[str, str, str], ...] = (
    ("topic", "topics", "topic"),
    ("pipeline", "pipelines", "data-pipeline"),
    ("mlmodel", "mlmodels", "mlmodel"),
    ("container", "containers", "container"),
    ("storedProcedure", "storedProcedures", "stored-procedure"),
    ("query", "queries", "query"),
    ("dashboardDataModel", "dashboardDataModels", "dashboard-data-model"),
    ("searchIndex", "searchIndexes", "search-index"),
    ("chart", "charts", "chart"),
    # P3-B Drive 族四类（document 收编面）：v2 共享单表零迁移加法
    ("file", "files", "file"),
    ("directory", "directories", "directory"),
    ("spreadsheet", "spreadsheets", "spreadsheet"),
    ("worksheet", "worksheets", "worksheet"),
)

ASSET_V2_SPECS: dict[str, EntitySpec] = {
    entity_type: EntitySpec(
        entity_type=entity_type,
        collection_path=collection_path,
        model=OmAssetEntity,
        version_model=OmAssetEntityVersion,
        permission_resource=resource,
        create_schema=V2_ASSET_CREATE_SCHEMAS[entity_type],
        capabilities=(
            ALL_CAPABILITIES if entity_type != "query" else QUERY_ONLY_BULK_CAPABILITIES
        ),
        parent_field=ASSET_PARENT_FIELD.get(entity_type),
        list_filter_resolvers=(asset_tree_filter,),
        payload_normalizer=(
            _normalize_query_payload if entity_type == "query" else None
        ),
    )
    for entity_type, collection_path, resource in ASSET_V2_ENTITY_TYPES
}
