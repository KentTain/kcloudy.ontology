"""资产实体族 v2 payload Schema（OM 契约 camelCase，未知字段透传）

九类资产（topic/pipeline/mlmodel/container/storedProcedure/query/
dashboardDataModel/searchIndex/chart）各自的 create 校验形态：
父容器统一为 parent = 父 FQN（沿用既有 AssetCreate 简化约定，
OM 原生嵌套 EntityReference 由引擎序列化侧还原）。
"""

from ontology.schemas.asset.assets_v2.create_schemas import (
    CHART_CREATE,
    CONTAINER_CREATE,
    DASHBOARD_DATA_MODEL_CREATE,
    MLMODEL_CREATE,
    PIPELINE_CREATE,
    QUERY_CREATE,
    SEARCH_INDEX_CREATE,
    STORED_PROCEDURE_CREATE,
    TOPIC_CREATE,
    V2_ASSET_CREATE_SCHEMAS,
)

__all__ = [
    "CHART_CREATE",
    "CONTAINER_CREATE",
    "DASHBOARD_DATA_MODEL_CREATE",
    "MLMODEL_CREATE",
    "PIPELINE_CREATE",
    "QUERY_CREATE",
    "SEARCH_INDEX_CREATE",
    "STORED_PROCEDURE_CREATE",
    "TOPIC_CREATE",
    "V2_ASSET_CREATE_SCHEMAS",
]
