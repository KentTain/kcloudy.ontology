"""本体应用模型：本体中心工作区的业务边界（D3 对齐 alon OntologyProject）

应用是本体域全部工作区数据（Fuseki 图按 tenant+application 派生）与
异步任务的归属边界；name 为稳定标识（API 路径段），创建后不可改。
"""

import re

from sqlalchemy import Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from framework.database.mixins.audit import AuditMixin
from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel

APPLICATION_NAME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{2,63}$")

APPLICATION_CONFIG_KEYS = ("productDomains", "metadataSources", "linkedGlossaries")
# 图标扩展键（字符串单值，非数组）：iconKey 内置 lucide 键、iconFileId 文档库文件引用
APPLICATION_ICON_CONFIG_KEYS = ("iconKey", "iconFileId")


class OmOntologyApplication(BaseModel, TenantMixin, AuditMixin):
    """本体应用：config 承载业务域/关联数据源/关联术语表三组关联配置"""

    __tablename__ = "om_ontology_application"
    __table_comment__ = "本体应用"

    name: Mapped[str] = mapped_column(String(64), nullable=False, comment="稳定标识（API 路径用，创建后不可改）")
    display_name: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="展示名（缺失时前端回退 name）")
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment="应用说明")
    config: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
        comment="关联配置 {productDomains, metadataSources, linkedGlossaries}",
    )

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint("tenant_id", "name", name="uq_om_ontology_application_tenant_name"),
            Index("ix_om_ontology_application_tenant", "tenant_id", "created_at"),
            {"comment": cls.__table_comment__},
        )
