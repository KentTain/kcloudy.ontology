"""质量域模型：测试套件与用例实体族 / 测试定义实体族 / 结果与状态"""

from datetime import datetime
from sqlalchemy import DateTime, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class TestSuiteEntity(OntologyEntityBase):
    """测试套件（逻辑套件根级；executable 绑定经 testCase.entityLink）"""

    __tablename__ = "test_suite_entity"
    __table_comment__ = "测试套件实体"


class TestSuiteEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "test_suite_entity_version"
    __table_comment__ = "测试套件版本历史"


class TestCaseEntity(OntologyEntityBase):
    """测试用例定义（FQN = suite.fqn.name；entityLink/参数/阈值在 payload）"""

    __tablename__ = "test_case_entity"
    __table_comment__ = "测试用例实体"


class TestCaseEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "test_case_entity_version"
    __table_comment__ = "测试用例版本历史"


class OmTestDefinitionEntity(OntologyEntityBase):
    """测试定义（entityType/parameterSchema/description 在 payload）"""

    __tablename__ = "om_test_definition"
    __table_comment__ = "质量测试定义实体"


class OmTestDefinitionEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "om_test_definition_version"
    __table_comment__ = "质量测试定义版本历史"


class OmTestCaseResult(BaseModel, TenantMixin):
    """用例结果存储面：同租户内 (case_fqn, timestamp) 唯一"""

    __tablename__ = "om_test_case_result"
    __table_comment__ = "质量测试用例结果"

    case_fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="用例 FQN")
    case_id: Mapped[str | None] = mapped_column(String(36), nullable=True, comment="用例实体 ID")
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="结果时间戳（唯一键一半）"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, comment="Success/Failed/Aborted")
    result_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="结果详情")
    tester: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="执行方标识")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "case_fqn",
                "timestamp",
                name="uq_om_test_case_result_ts",
            ),
            Index("ix_om_test_case_result_lookup", "tenant_id", "case_fqn", "timestamp"),
            {"comment": cls.__table_comment__},
        )


class OmIncidentStatus(BaseModel, TenantMixin):
    """incident 状态机记录：stateId 分组 + 状态序列不可跳序"""

    __tablename__ = "om_incident_status"
    __table_comment__ = "质量事件状态流转记录"

    state_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="incident 分组 ID")
    case_fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="关联用例 FQN")
    state: Mapped[str] = mapped_column(
        String(16), nullable=False, comment="New/Acknowledged/Assigned/Resolved"
    )
    assignee: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="处理人（iam 用户）")
    message: Mapped[str | None] = mapped_column(String(2048), nullable=True, comment="流转说明")
    updated_by: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="流转操作人")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index("ix_om_incident_status_group", "tenant_id", "state_id", "created_at"),
            Index("ix_om_incident_status_case", "tenant_id", "case_fqn"),
            {"comment": cls.__table_comment__},
        )


class OmDimensionResult(BaseModel, TenantMixin):
    """维度结果：同租户内 (case_fqn, dimension, timestamp) 唯一"""

    __tablename__ = "om_dimension_result"
    __table_comment__ = "质量维度评估结果"

    case_fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="用例 FQN")
    dimension: Mapped[str] = mapped_column(String(64), nullable=False, comment="维度名（如 completeness）")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, comment="结果时间戳")
    score: Mapped[float | None] = mapped_column(Numeric(20, 6), nullable=True, comment="维度得分")
    result_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="维度结果详情")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "case_fqn",
                "dimension",
                "timestamp",
                name="uq_om_dimension_result_ts",
            ),
            Index("ix_om_dimension_result_lookup", "tenant_id", "case_fqn", "timestamp"),
            {"comment": cls.__table_comment__},
        )
