"""本体异步任务模型（双中心批 E：推理/实例生成/SHACL/发布四类）"""

from sqlalchemy import DateTime, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from framework.database.mixins.audit import AuditMixin
from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel

JOB_TYPES = ("INFERENCE", "INDIVIDUAL_GENERATION", "SHACL_VALIDATION", "RELEASE_PUBLISH")
JOB_STATUSES = ("QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED")
JOB_TERMINAL_STATUSES = ("SUCCEEDED", "FAILED", "CANCELLED")


class OmOntologyJob(BaseModel, TenantMixin, AuditMixin):
    """本体异步任务：job 行为状态源（framework/tasks 消息仅触发），终态不可逆"""

    __tablename__ = "om_ontology_job"
    __table_comment__ = "本体异步任务"

    job_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="INFERENCE/INDIVIDUAL_GENERATION/SHACL_VALIDATION/RELEASE_PUBLISH")
    application_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="所属本体应用 id（跨表无外键，应用层校验）")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="QUEUED", server_default="QUEUED", comment="QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED")
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"), comment="入参快照")
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True, comment="结果报告")
    error: Mapped[str | None] = mapped_column(Text, nullable=True, comment="失败原因")
    processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"), comment="已处理数")
    total: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="总数（缺失时前端按计数展示）")
    parent_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, comment="重试父任务（重试创建新 job）")
    submitted_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"), comment="提交时间")
    started_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True, comment="开始时间")
    finished_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True, comment="终态时间")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index("ix_om_ontology_job_app", "tenant_id", "application_id", "status"),
            Index("ix_om_ontology_job_type", "tenant_id", "job_type", "status"),
            {"comment": cls.__table_comment__},
        )
