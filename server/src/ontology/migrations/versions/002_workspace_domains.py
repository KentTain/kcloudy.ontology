"""本体工作区双域表：本体应用 + 异步任务（迁移链 022/023 已并入）

Revision ID: 002_workspace_domains
Revises: 001_initial_schema
Create Date: 2026-11-01

- om_ontology_application：本体中心应用域（双中心批 A，对齐 alon
  OntologyProject，需求 Q2 连带裁定：不走 OM apps/marketplace，本模块自建
  实体）；name 为稳定标识（API 路径段），租户内唯一约束；config JSONB 承载
  productDomains/metadataSources/linkedGlossaries 三组关联配置
- om_ontology_job：本体异步任务（双中心批 E，推理/实例生成/SHACL/发布四
  类）；framework/tasks 消息仅触发，状态机在 job 行（QUEUED→RUNNING→
  SUCCEEDED/FAILED/CANCELLED，终态不可逆）；cancel 走 Redis 旗标，retry
  创建新 job 关联 parent_job_id
- 工作区 Fuseki 图本就按 tenant+application 派生（application 恒 default），
  无存量数据迁移
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "002_workspace_domains"
down_revision: str | None = "001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODULE_SCHEMA = "ontology"


def upgrade() -> None:
    op.create_table(
        "om_ontology_application",
        sa.Column("id", sa.String(length=36), nullable=False, comment="主键 UUID"),
        sa.Column("name", sa.String(length=64), nullable=False, comment="稳定标识（API 路径用，创建后不可改）"),
        sa.Column("display_name", sa.String(length=256), nullable=True, comment="展示名（缺失时前端回退 name）"),
        sa.Column("description", sa.Text(), nullable=True, comment="应用说明"),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
            comment="关联配置 {productDomains, metadataSources, linkedGlossaries}",
        ),
        sa.Column("tenant_id", sa.String(length=36), nullable=False, comment="租户 ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
        sa.Column("created_by", sa.String(length=36), nullable=True, comment="创建人"),
        sa.Column("updated_by", sa.String(length=36), nullable=True, comment="最近操作人"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_om_ontology_application_tenant_name"),
        schema=MODULE_SCHEMA,
        comment="本体应用",
    )
    op.create_index(
        "ix_om_ontology_application_tenant",
        "om_ontology_application",
        ["tenant_id", "created_at"],
        schema=MODULE_SCHEMA,
    )

    op.create_table(
        "om_ontology_job",
        sa.Column("id", sa.String(length=36), nullable=False, comment="主键 UUID"),
        sa.Column("job_type", sa.String(length=32), nullable=False, comment="INFERENCE/INDIVIDUAL_GENERATION/SHACL_VALIDATION/RELEASE_PUBLISH"),
        sa.Column("application_id", sa.String(length=36), nullable=False, comment="所属本体应用 id（跨表无外键，应用层校验）"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="QUEUED", comment="QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED"),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb"), comment="入参快照"),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True, comment="结果报告"),
        sa.Column("error", sa.Text(), nullable=True, comment="失败原因"),
        sa.Column("processed", sa.Integer(), nullable=False, server_default=sa.text("0"), comment="已处理数"),
        sa.Column("total", sa.Integer(), nullable=True, comment="总数（缺失时前端按计数展示）"),
        sa.Column("parent_job_id", sa.String(length=36), nullable=True, comment="重试父任务（重试创建新 job）"),
        sa.Column("tenant_id", sa.String(length=36), nullable=False, comment="租户 ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
        sa.Column("created_by", sa.String(length=36), nullable=True, comment="创建人"),
        sa.Column("updated_by", sa.String(length=36), nullable=True, comment="最近操作人"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="提交时间"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True, comment="开始时间"),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True, comment="终态时间"),
        sa.PrimaryKeyConstraint("id"),
        schema=MODULE_SCHEMA,
        comment="本体异步任务",
    )
    op.create_index(
        "ix_om_ontology_job_app",
        "om_ontology_job",
        ["tenant_id", "application_id", "status"],
        schema=MODULE_SCHEMA,
    )
    op.create_index(
        "ix_om_ontology_job_type",
        "om_ontology_job",
        ["tenant_id", "job_type", "status"],
        schema=MODULE_SCHEMA,
    )


def downgrade() -> None:
    op.drop_index("ix_om_ontology_job_type", table_name="om_ontology_job", schema=MODULE_SCHEMA)
    op.drop_index("ix_om_ontology_job_app", table_name="om_ontology_job", schema=MODULE_SCHEMA)
    op.drop_table("om_ontology_job", schema=MODULE_SCHEMA)
    op.drop_index("ix_om_ontology_application_tenant", table_name="om_ontology_application", schema=MODULE_SCHEMA)
    op.drop_table("om_ontology_application", schema=MODULE_SCHEMA)
