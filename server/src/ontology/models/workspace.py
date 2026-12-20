"""本体工作区关系表模型（映射治理批 A）

映射资源本体存 Fuseki 工作区图；修订历史是追加型审计数据，落关系表
（图内重述会让"查某映射的全部修订"变成按谓词反查，表结构更直接）。
"""

from sqlalchemy import Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from framework.database.mixins.audit import AuditMixin
from framework.database.mixins.tenant import TenantMixin
from framework.database.mixins.timestamp import TimestampMixin
from ontology.models import BaseModel

REVISION_ACTIONS = ("create", "update", "review", "delete")


class OmMappingRevision(BaseModel, TenantMixin, AuditMixin, TimestampMixin):
    """映射修订历史：create/update/review/delete 四类动作的追加审计"""

    __tablename__ = "om_mapping_revision"
    __table_comment__ = "映射修订历史"

    mapping_id: Mapped[str] = mapped_column(String(64), nullable=False, comment="被修订映射的资源 URI（图内 id）")
    application_id: Mapped[str] = mapped_column(String(64), nullable=False, comment="归属应用（应用删除时随映射语义失效，不级联删）")
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False, comment="同一映射内自增（1 起）")
    action: Mapped[str] = mapped_column(String(16), nullable=False, comment="create/update/review/delete")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"), comment="动作发生时的映射版本")
    operator_id: Mapped[str] = mapped_column(String(64), nullable=False, default="system", server_default="system", comment="操作人（缺失记 system）")
    comment: Mapped[str | None] = mapped_column(Text, nullable=True, comment="审核意见（create/update 为空）")
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, comment="变更后的完整映射内容（delete 存变更前内容）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            # 同一映射内 revision_no 自增唯一；前缀 (tenant_id, mapping_id) 同时
            # 服务详情按映射查历史（租户过滤恒在），不另建冗余索引
            Index("uq_om_mapping_revision_no", "tenant_id", "mapping_id", "revision_no", unique=True),
            {"comment": cls.__table_comment__},
        )
