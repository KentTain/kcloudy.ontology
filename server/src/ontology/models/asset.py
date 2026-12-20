"""资产域模型：八类资产实体族 + OM 资产实体族"""

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class DatabaseEntity(OntologyEntityBase):
    """数据库资产（FQN = databaseService.fqn.name）"""

    __tablename__ = "database_entity"
    __table_comment__ = "数据库实体"


class DatabaseEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "database_entity_version"
    __table_comment__ = "数据库版本历史"


class DatabaseSchemaEntity(OntologyEntityBase):
    """数据库 Schema（FQN = database.fqn.name）"""

    __tablename__ = "database_schema_entity"
    __table_comment__ = "数据库 Schema 实体"


class DatabaseSchemaEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "database_schema_entity_version"
    __table_comment__ = "数据库 Schema 版本历史"


class TableEntity(OntologyEntityBase):
    """数据表资产（FQN = databaseSchema.fqn.name；columns 内嵌 payload）"""

    __tablename__ = "table_entity"
    __table_comment__ = "数据表实体"


class TableEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "table_entity_version"
    __table_comment__ = "数据表版本历史"


class DashboardEntity(OntologyEntityBase):
    """看板资产（FQN = dashboardService.fqn.name；charts 内嵌 payload）"""

    __tablename__ = "dashboard_entity"
    __table_comment__ = "看板实体"


class DashboardEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "dashboard_entity_version"
    __table_comment__ = "看板版本历史"


class ApiCollectionEntity(OntologyEntityBase):
    """API 集合（FQN = apiService.fqn.name）"""

    __tablename__ = "api_collection_entity"
    __table_comment__ = "API 集合实体"


class ApiCollectionEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "api_collection_entity_version"
    __table_comment__ = "API 集合版本历史"


class ApiEndpointEntity(OntologyEntityBase):
    """API 端点（FQN = apiCollection.fqn.name）"""

    __tablename__ = "api_endpoint_entity"
    __table_comment__ = "API 端点实体"


class ApiEndpointEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "api_endpoint_entity_version"
    __table_comment__ = "API 端点版本历史"


class OmAssetEntity(OntologyEntityBase):
    """通用资产实体（entityType 区分 topic/pipeline 等九类）"""

    __tablename__ = "om_asset_entity"
    __table_comment__ = "通用资产实体（entityType 区分九类）"

    entity_type: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True, comment="资产实体类型（OM entityType）"
    )

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "entity_type",
                "fully_qualified_name",
                name="uq_om_asset_entity_tenant_type_fqn",
            ),
            {"comment": cls.__table_comment__},
        )


class OmAssetEntityVersion(OntologyEntityVersionBase):
    """通用资产版本历史"""

    __tablename__ = "om_asset_entity_version"
    __table_comment__ = "通用资产版本历史"
