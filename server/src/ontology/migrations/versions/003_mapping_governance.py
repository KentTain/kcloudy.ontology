"""映射治理：映射修订历史表（本体中心详情与映射治理增强 批 A）

Revision ID: 003_mapping_governance
Revises: 002_workspace_domains
Create Date: 2026-12-08

- om_mapping_revision：映射修订历史（create/update/review/delete 追加
  审计）。映射资源本体存 Fuseki 工作区图，修订是追加型审计数据落关系
  表——图内重述会让"查某映射的全部修订"变成按谓词反查。唯一约束
  (tenant_id, mapping_id, revision_no) 前缀同时服务详情按映射查历史，
  不另建冗余索引。
- 工作区图新增五个谓词（om:createdBy/createdAt/reviewedBy/reviewedAt/
  reviewComment）为图数据写入，无图结构变更、无本迁移内容。
- 存量映射修订历史从上线后开始（详情显示"未记录"），无存量数据迁移。
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "003_mapping_governance"
down_revision: str | None = "002_workspace_domains"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODULE_SCHEMA = "ontology"


def upgrade() -> None:
    op.create_table(
        "om_mapping_revision",
        sa.Column("id", sa.String(length=36), nullable=False, comment="主键 UUID"),
        sa.Column("mapping_id", sa.String(length=64), nullable=False, comment="被修订映射的资源 URI（图内 id）"),
        sa.Column("application_id", sa.String(length=64), nullable=False, comment="归属应用（应用删除时随映射语义失效，不级联删）"),
        sa.Column("revision_no", sa.Integer(), nullable=False, comment="同一映射内自增（1 起）"),
        sa.Column("action", sa.String(length=16), nullable=False, comment="create/update/review/delete"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("0"), comment="动作发生时的映射版本"),
        sa.Column("operator_id", sa.String(length=64), nullable=False, server_default="system", comment="操作人（缺失记 system）"),
        sa.Column("comment", sa.Text(), nullable=True, comment="审核意见（create/update 为空）"),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment="变更后的完整映射内容（delete 存变更前内容）"),
        sa.Column("tenant_id", sa.String(length=36), nullable=False, comment="租户 ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
        sa.Column("created_by", sa.String(length=36), nullable=True, comment="创建人"),
        sa.Column("updated_by", sa.String(length=36), nullable=True, comment="最近操作人"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "mapping_id", "revision_no", name="uq_om_mapping_revision_no"),
        schema=MODULE_SCHEMA,
        comment="映射修订历史",
    )


def downgrade() -> None:
    op.drop_table("om_mapping_revision", schema=MODULE_SCHEMA)
