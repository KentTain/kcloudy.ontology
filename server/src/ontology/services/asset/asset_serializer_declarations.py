"""资产族序列化读面声明（根服务/父引用富化 + 表列 FQN 物化）

本模块 import 即向 framework/entity/serializer 注册表登记声明——
兼容壳（ontology/services/entity/entity_serializer.py）导入本模块时生效。
"""

from framework.entity.serializer import (
    ReferenceEnrichment,
    register_read_completion,
    register_reference_enrichment,
)
from ontology.models.asset import TableEntity

# 资产族 -> 根服务 OM 类型映射（C5 D2：vendor 实体模型 service 引用回路必需；
# query 无父容器、searchIndex 的 searchService 未建模，均不注入）
ASSET_SERVICE_TYPE: dict[str, str] = {
    "database": "databaseService",
    "databaseSchema": "databaseService",
    "table": "databaseService",
    "storedProcedure": "databaseService",
    "dashboard": "dashboardService",
    "chart": "dashboardService",
    "dashboardDataModel": "dashboardService",
    "apiCollection": "apiService",
    "apiEndpoint": "apiService",
    "topic": "messagingService",
    "pipeline": "pipelineService",
    "mlmodel": "mlmodelService",
    "container": "storageService",
    # P3-B Drive 族四类（service 引用回路 + FQN 首段兜底）
    "directory": "driveService",
    "file": "driveService",
    "spreadsheet": "driveService",
    "worksheet": "driveService",
}


# 资产族 payload 既有浅父引用（create_asset 只写 fullyQualifiedName）需要富化的
# 键与目标实体类型（vendor 实体模型对 EntityReference 的 id 必填，浅引用回路
# 校验失败；OM 自身响应同样回填富引用）
ASSET_PARENT_REFS: dict[str, tuple[tuple[str, str], ...]] = {
    "table": (("databaseSchema", "databaseSchema"),),
    "databaseSchema": (("database", "database"),),
    "apiEndpoint": (("apiCollection", "apiCollection"),),
    "storedProcedure": (("databaseSchema", "databaseSchema"),),
}


def _materialize_column_fqns(entity, result: dict) -> dict:
    """表列补 fullyQualifiedName（OM 契约每列携带列级 FQN）

    平台存储不落列级 FQN，读出按表 FQN 物化（{table_fqn}.{column}）——
    vendored 血缘解析 get_column_fqn 按该键取列，缺失时 query lineage
    列级血缘静默全丢（列遍历 AttributeError 被 debug 日志吞掉）。
    """
    if not isinstance(entity, TableEntity):
        return result
    columns = result.get("columns")
    table_fqn = result.get("fullyQualifiedName")
    if not isinstance(columns, list) or not table_fqn:
        return result
    result["columns"] = [
        {**col, "fullyQualifiedName": f"{table_fqn}.{col['name']}"}
        if isinstance(col, dict) and col.get("name") and not col.get("fullyQualifiedName")
        else col
        for col in columns
    ]
    return result


for _entity_type, _service_type in ASSET_SERVICE_TYPE.items():
    register_reference_enrichment(
        _entity_type,
        ReferenceEnrichment(
            service_type=_service_type,
            parent_refs=ASSET_PARENT_REFS.get(_entity_type, ()),
        ),
    )

register_read_completion(_materialize_column_fqns)
