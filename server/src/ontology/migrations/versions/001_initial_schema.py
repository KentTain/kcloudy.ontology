"""Ontology 模块全量初始 schema（迁移链 002~021 已并入）

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-09-25

- 创建 ontology schema 并预防性启用扩展：pgvector（P2 向量召回）、
  pg_jieba（中文全文）、Apache AGE（P3 元数据级知识图谱）、uuid-ossp
- 70 张表：实体族（核心列 + payload JSONB + 版本快照 + 软删标记 deleted）、
  共享边表 entity_relation、向量索引表 entity_embedding（HNSW 余弦）、
  质量/告警/洞察/数据面/协作/契约等 OM 对等子域表
- 历史数据迁移（014 内置质量定义种子、020 术语关系类型种子、021 默认自动化
  规则种子）不并入：020 关系类型由注册表服务首次访问惰性物化（全部租户）；
  014/021 为默认租户一次性写入，按数据处理迁移舍弃，需要时经 API 重建
- 表与列中文注释随模型 __table_comment__/comment 统一带出
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import VECTOR

# revision identifiers, used by Alembic.
revision: str = "001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODULE_SCHEMA = "ontology"


def upgrade() -> None:
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {MODULE_SCHEMA}")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_jieba")
    op.execute("CREATE EXTENSION IF NOT EXISTS age")
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    op.create_table('api_collection_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_api_collection_entity_tenant_fqn'),
    schema='ontology',
    comment='API 集合实体'
    )
    op.create_index(op.f('ix_ontology_api_collection_entity_deleted'), 'api_collection_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_api_collection_entity_name'), 'api_collection_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_api_collection_entity_tenant_id'), 'api_collection_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('api_collection_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_api_collection_entity_version_entity_version'),
    schema='ontology',
    comment='API 集合版本历史'
    )
    op.create_index(op.f('ix_ontology_api_collection_entity_version_entity_id'), 'api_collection_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_api_collection_entity_version_tenant_id'), 'api_collection_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('api_endpoint_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_api_endpoint_entity_tenant_fqn'),
    schema='ontology',
    comment='API 端点实体'
    )
    op.create_index(op.f('ix_ontology_api_endpoint_entity_deleted'), 'api_endpoint_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_api_endpoint_entity_name'), 'api_endpoint_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_api_endpoint_entity_tenant_id'), 'api_endpoint_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('api_endpoint_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_api_endpoint_entity_version_entity_version'),
    schema='ontology',
    comment='API 端点版本历史'
    )
    op.create_index(op.f('ix_ontology_api_endpoint_entity_version_entity_id'), 'api_endpoint_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_api_endpoint_entity_version_tenant_id'), 'api_endpoint_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('classification_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_classification_entity_tenant_fqn'),
    schema='ontology',
    comment='分类实体'
    )
    op.create_index(op.f('ix_ontology_classification_entity_deleted'), 'classification_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_classification_entity_name'), 'classification_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_classification_entity_tenant_id'), 'classification_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('classification_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_classification_entity_version_entity_version'),
    schema='ontology',
    comment='分类版本历史'
    )
    op.create_index(op.f('ix_ontology_classification_entity_version_entity_id'), 'classification_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_classification_entity_version_tenant_id'), 'classification_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('dashboard_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_dashboard_entity_tenant_fqn'),
    schema='ontology',
    comment='看板实体'
    )
    op.create_index(op.f('ix_ontology_dashboard_entity_deleted'), 'dashboard_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_dashboard_entity_name'), 'dashboard_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_dashboard_entity_tenant_id'), 'dashboard_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('dashboard_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_dashboard_entity_version_entity_version'),
    schema='ontology',
    comment='看板版本历史'
    )
    op.create_index(op.f('ix_ontology_dashboard_entity_version_entity_id'), 'dashboard_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_dashboard_entity_version_tenant_id'), 'dashboard_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('data_product_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_data_product_entity_tenant_fqn'),
    schema='ontology',
    comment='数据产品实体'
    )
    op.create_index(op.f('ix_ontology_data_product_entity_deleted'), 'data_product_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_data_product_entity_name'), 'data_product_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_data_product_entity_tenant_id'), 'data_product_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('data_product_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_data_product_entity_version_entity_version'),
    schema='ontology',
    comment='数据产品版本历史'
    )
    op.create_index(op.f('ix_ontology_data_product_entity_version_entity_id'), 'data_product_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_data_product_entity_version_tenant_id'), 'data_product_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('database_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_database_entity_tenant_fqn'),
    schema='ontology',
    comment='数据库实体'
    )
    op.create_index(op.f('ix_ontology_database_entity_deleted'), 'database_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_database_entity_name'), 'database_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_database_entity_tenant_id'), 'database_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('database_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_database_entity_version_entity_version'),
    schema='ontology',
    comment='数据库版本历史'
    )
    op.create_index(op.f('ix_ontology_database_entity_version_entity_id'), 'database_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_database_entity_version_tenant_id'), 'database_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('database_schema_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_database_schema_entity_tenant_fqn'),
    schema='ontology',
    comment='数据库 Schema 实体'
    )
    op.create_index(op.f('ix_ontology_database_schema_entity_deleted'), 'database_schema_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_database_schema_entity_name'), 'database_schema_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_database_schema_entity_tenant_id'), 'database_schema_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('database_schema_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_database_schema_entity_version_entity_version'),
    schema='ontology',
    comment='数据库 Schema 版本历史'
    )
    op.create_index(op.f('ix_ontology_database_schema_entity_version_entity_id'), 'database_schema_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_database_schema_entity_version_tenant_id'), 'database_schema_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('domain_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_domain_entity_tenant_fqn'),
    schema='ontology',
    comment='业务域实体'
    )
    op.create_index(op.f('ix_ontology_domain_entity_deleted'), 'domain_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_domain_entity_name'), 'domain_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_domain_entity_tenant_id'), 'domain_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('domain_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_domain_entity_version_entity_version'),
    schema='ontology',
    comment='业务域版本历史'
    )
    op.create_index(op.f('ix_ontology_domain_entity_version_entity_id'), 'domain_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_domain_entity_version_tenant_id'), 'domain_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('entity_embedding',
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='实体类型'),
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('content_text', sa.Text(), nullable=False, comment='参与向量化的文本'),
    sa.Column('embedding', VECTOR(dim=1024), nullable=False, comment='实体文本向量'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_type', 'entity_id', name='uq_entity_embedding_entity'),
    schema='ontology',
    comment='实体嵌入向量表'
    )
    op.create_index('ix_ontology_entity_embedding_entity_id', 'entity_embedding', ['entity_id'], unique=False, schema='ontology')
    op.create_index('ix_ontology_entity_embedding_hnsw', 'entity_embedding', ['embedding'], unique=False, schema='ontology', postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_index(op.f('ix_ontology_entity_embedding_tenant_id'), 'entity_embedding', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('entity_relation',
    sa.Column('from_id', sa.String(length=36), nullable=False, comment='起点实体 ID'),
    sa.Column('to_id', sa.String(length=36), nullable=False, comment='终点实体 ID'),
    sa.Column('from_entity', sa.String(length=64), nullable=False, comment='起点实体类型'),
    sa.Column('to_entity', sa.String(length=64), nullable=False, comment='终点实体类型'),
    sa.Column('relation', sa.String(length=64), nullable=False, comment='关系类别'),
    sa.Column('edge_json', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='关系细节（如 relationType/列级血缘）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'from_id', 'to_id', 'relation', name='uq_entity_relation_edge'),
    schema='ontology',
    comment='实体关系边表'
    )
    op.create_index(op.f('ix_ontology_entity_relation_from_id'), 'entity_relation', ['from_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_entity_relation_tenant_id'), 'entity_relation', ['tenant_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_entity_relation_to_id'), 'entity_relation', ['to_id'], unique=False, schema='ontology')
    op.create_table('glossary_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_glossary_entity_tenant_fqn'),
    schema='ontology',
    comment='术语表实体'
    )
    op.create_index(op.f('ix_ontology_glossary_entity_deleted'), 'glossary_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_glossary_entity_name'), 'glossary_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_glossary_entity_tenant_id'), 'glossary_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('glossary_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_glossary_entity_version_entity_version'),
    schema='ontology',
    comment='术语表版本历史'
    )
    op.create_index(op.f('ix_ontology_glossary_entity_version_entity_id'), 'glossary_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_glossary_entity_version_tenant_id'), 'glossary_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('glossary_term_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_glossary_term_entity_tenant_fqn'),
    schema='ontology',
    comment='术语实体'
    )
    op.create_index(op.f('ix_ontology_glossary_term_entity_deleted'), 'glossary_term_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_glossary_term_entity_name'), 'glossary_term_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_glossary_term_entity_tenant_id'), 'glossary_term_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('glossary_term_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_glossary_term_entity_version_entity_version'),
    schema='ontology',
    comment='术语版本历史'
    )
    op.create_index(op.f('ix_ontology_glossary_term_entity_version_entity_id'), 'glossary_term_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_glossary_term_entity_version_tenant_id'), 'glossary_term_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('ingestion_pipeline_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_ingestion_pipeline_entity_tenant_fqn'),
    schema='ontology',
    comment='摄取管线实体'
    )
    op.create_index(op.f('ix_ontology_ingestion_pipeline_entity_deleted'), 'ingestion_pipeline_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_ingestion_pipeline_entity_name'), 'ingestion_pipeline_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_ingestion_pipeline_entity_tenant_id'), 'ingestion_pipeline_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('ingestion_pipeline_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_ingestion_pipeline_entity_version_entity_version'),
    schema='ontology',
    comment='摄取管线版本历史'
    )
    op.create_index(op.f('ix_ontology_ingestion_pipeline_entity_version_entity_id'), 'ingestion_pipeline_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_ingestion_pipeline_entity_version_tenant_id'), 'ingestion_pipeline_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('metric_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_metric_entity_tenant_fqn'),
    schema='ontology',
    comment='指标实体'
    )
    op.create_index(op.f('ix_ontology_metric_entity_deleted'), 'metric_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_metric_entity_name'), 'metric_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_metric_entity_tenant_id'), 'metric_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('metric_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_metric_entity_version_entity_version'),
    schema='ontology',
    comment='指标版本历史'
    )
    op.create_index(op.f('ix_ontology_metric_entity_version_entity_id'), 'metric_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_metric_entity_version_tenant_id'), 'metric_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_alert_delivery',
    sa.Column('subscription_id', sa.String(length=36), nullable=False, comment='订阅 ID'),
    sa.Column('subscription_name', sa.String(length=256), nullable=False, comment='订阅名称'),
    sa.Column('event_id', sa.String(length=64), nullable=False, comment='触发事件 ID'),
    sa.Column('event_type', sa.String(length=32), nullable=False, comment='变更类型'),
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='实体类型'),
    sa.Column('entity_fqn', sa.String(length=1024), nullable=False, comment='实体 FQN'),
    sa.Column('destination_type', sa.String(length=32), nullable=False, comment='目的地类型'),
    sa.Column('destination_url', sa.String(length=1024), nullable=False, comment='目的地地址'),
    sa.Column('status', sa.String(length=16), nullable=False, comment='success/failed/dead'),
    sa.Column('attempts', sa.Integer(), nullable=False, comment='投递尝试次数'),
    sa.Column('last_error', sa.String(length=2048), nullable=True, comment='最近错误'),
    sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True, comment='成功投递时间'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='告警投递观测'
    )
    op.create_index('ix_om_alert_delivery_status', 'om_alert_delivery', ['tenant_id', 'status'], unique=False, schema='ontology')
    op.create_index('ix_om_alert_delivery_sub', 'om_alert_delivery', ['tenant_id', 'subscription_id', 'created_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_alert_delivery_tenant_id'), 'om_alert_delivery', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_announcement',
    sa.Column('name', sa.String(length=256), nullable=False, comment='公告名（租户内唯一语义由业务校验）'),
    sa.Column('display_name', sa.String(length=256), nullable=True, comment='展示名'),
    sa.Column('description', sa.Text(), nullable=True, comment='公告内容（Markdown）'),
    sa.Column('entity_link', sa.String(length=2048), nullable=False, comment='OM entityLink <#E::type::fqn>'),
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='目标实体类型'),
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='目标实体 ID'),
    sa.Column('start_time', sa.DateTime(timezone=True), nullable=False, comment='生效时间'),
    sa.Column('end_time', sa.DateTime(timezone=True), nullable=False, comment='失效时间'),
    sa.Column('created_by', sa.String(length=256), nullable=False, comment='发布人（iam 用户 ID）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='实体公告'
    )
    op.create_index('ix_om_announcement_entity', 'om_announcement', ['tenant_id', 'entity_type', 'entity_id'], unique=False, schema='ontology')
    op.create_index('ix_om_announcement_window', 'om_announcement', ['tenant_id', 'end_time'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_announcement_tenant_id'), 'om_announcement', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_asset_entity',
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='资产实体类型（OM entityType）'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_type', 'fully_qualified_name', name='uq_om_asset_entity_tenant_type_fqn'),
    schema='ontology',
    comment='通用资产实体（entityType 区分九类）'
    )
    op.create_index(op.f('ix_ontology_om_asset_entity_deleted'), 'om_asset_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_asset_entity_entity_type'), 'om_asset_entity', ['entity_type'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_asset_entity_name'), 'om_asset_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_asset_entity_tenant_id'), 'om_asset_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_asset_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_om_asset_entity_version_entity_version'),
    schema='ontology',
    comment='通用资产版本历史'
    )
    op.create_index(op.f('ix_ontology_om_asset_entity_version_entity_id'), 'om_asset_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_asset_entity_version_tenant_id'), 'om_asset_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_custom_property',
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='适用实体类型'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='属性键名'),
    sa.Column('display_name', sa.String(length=256), nullable=True, comment='展示名'),
    sa.Column('description', sa.Text(), nullable=True, comment='说明'),
    sa.Column('property_type', sa.String(length=32), nullable=False, comment='string/int/boolean/markdown/enum/date'),
    sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False, comment='类型配置（enum options / maxLength 等）'),
    sa.Column('created_by', sa.String(length=256), nullable=True, comment='创建人'),
    sa.Column('updated_by', sa.String(length=256), nullable=True, comment='最近操作人'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_type', 'name', name='uq_om_custom_property_tenant'),
    schema='ontology',
    comment='自定义属性定义'
    )
    op.create_index('ix_om_custom_property_type', 'om_custom_property', ['tenant_id', 'entity_type'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_custom_property_tenant_id'), 'om_custom_property', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_custom_unit',
    sa.Column('name', sa.String(length=256), nullable=False, comment='单位名（租户内唯一）'),
    sa.Column('display_name', sa.String(length=256), nullable=True, comment='展示名'),
    sa.Column('description', sa.String(length=1024), nullable=True, comment='描述'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='扩展属性'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'name', name='uq_om_custom_unit_tenant_name'),
    schema='ontology',
    comment='指标自定义单位'
    )
    op.create_index(op.f('ix_ontology_om_custom_unit_name'), 'om_custom_unit', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_custom_unit_tenant_id'), 'om_custom_unit', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_data_contract_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_om_data_contract_entity_tenant_fqn'),
    schema='ontology',
    comment='数据契约实体'
    )
    op.create_index(op.f('ix_ontology_om_data_contract_entity_deleted'), 'om_data_contract_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_data_contract_entity_name'), 'om_data_contract_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_data_contract_entity_tenant_id'), 'om_data_contract_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_data_contract_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_om_data_contract_entity_version_entity_version'),
    schema='ontology',
    comment='数据契约版本历史'
    )
    op.create_index(op.f('ix_ontology_om_data_contract_entity_version_entity_id'), 'om_data_contract_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_data_contract_entity_version_tenant_id'), 'om_data_contract_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_dimension_result',
    sa.Column('case_fqn', sa.String(length=1024), nullable=False, comment='用例 FQN'),
    sa.Column('dimension', sa.String(length=64), nullable=False, comment='维度名（如 completeness）'),
    sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False, comment='结果时间戳'),
    sa.Column('score', sa.Numeric(precision=20, scale=6), nullable=True, comment='维度得分'),
    sa.Column('result_data', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='维度结果详情'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'case_fqn', 'dimension', 'timestamp', name='uq_om_dimension_result_ts'),
    schema='ontology',
    comment='质量维度评估结果'
    )
    op.create_index('ix_om_dimension_result_lookup', 'om_dimension_result', ['tenant_id', 'case_fqn', 'timestamp'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_dimension_result_tenant_id'), 'om_dimension_result', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_event_subscription',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_om_event_subscription_tenant_fqn'),
    schema='ontology',
    comment='告警事件订阅实体'
    )
    op.create_index(op.f('ix_ontology_om_event_subscription_deleted'), 'om_event_subscription', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_event_subscription_name'), 'om_event_subscription', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_event_subscription_tenant_id'), 'om_event_subscription', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_event_subscription_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_om_event_subscription_version_entity_version'),
    schema='ontology',
    comment='事件订阅版本历史'
    )
    op.create_index(op.f('ix_ontology_om_event_subscription_version_entity_id'), 'om_event_subscription_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_event_subscription_version_tenant_id'), 'om_event_subscription_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_incident_status',
    sa.Column('state_id', sa.String(length=36), nullable=False, comment='incident 分组 ID'),
    sa.Column('case_fqn', sa.String(length=1024), nullable=False, comment='关联用例 FQN'),
    sa.Column('state', sa.String(length=16), nullable=False, comment='New/Acknowledged/Assigned/Resolved'),
    sa.Column('assignee', sa.String(length=256), nullable=True, comment='处理人（iam 用户）'),
    sa.Column('message', sa.String(length=2048), nullable=True, comment='流转说明'),
    sa.Column('updated_by', sa.String(length=256), nullable=True, comment='流转操作人'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='质量事件状态流转记录'
    )
    op.create_index('ix_om_incident_status_case', 'om_incident_status', ['tenant_id', 'case_fqn'], unique=False, schema='ontology')
    op.create_index('ix_om_incident_status_group', 'om_incident_status', ['tenant_id', 'state_id', 'created_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_incident_status_tenant_id'), 'om_incident_status', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_insight_chart',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_om_insight_chart_tenant_fqn'),
    schema='ontology',
    comment='洞察图表实体'
    )
    op.create_index(op.f('ix_ontology_om_insight_chart_deleted'), 'om_insight_chart', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_insight_chart_name'), 'om_insight_chart', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_insight_chart_tenant_id'), 'om_insight_chart', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_insight_chart_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_om_insight_chart_version_entity_version'),
    schema='ontology',
    comment='洞察图表版本历史'
    )
    op.create_index(op.f('ix_ontology_om_insight_chart_version_entity_id'), 'om_insight_chart_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_insight_chart_version_tenant_id'), 'om_insight_chart_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_kpi',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_om_kpi_tenant_fqn'),
    schema='ontology',
    comment='KPI 实体'
    )
    op.create_index(op.f('ix_ontology_om_kpi_deleted'), 'om_kpi', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_kpi_name'), 'om_kpi', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_kpi_tenant_id'), 'om_kpi', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_kpi_result',
    sa.Column('kpi_id', sa.String(length=36), nullable=False, comment='KPI 实体 ID'),
    sa.Column('kpi_fqn', sa.String(length=1024), nullable=False, comment='KPI FQN'),
    sa.Column('evaluated_at', sa.DateTime(timezone=True), nullable=False, comment='评估时间窗锚点'),
    sa.Column('value', sa.Numeric(precision=20, scale=6), nullable=False, comment='评估值'),
    sa.Column('target_value', sa.Numeric(precision=20, scale=6), nullable=True, comment='目标值快照'),
    sa.Column('met_target', sa.Boolean(), nullable=True, comment='是否达标'),
    sa.Column('produced_at', sa.DateTime(timezone=True), nullable=False, comment='结果产出时间（新鲜度）'),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='评估明细'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='KPI 评估结果'
    )
    op.create_index('ix_om_kpi_result_lookup', 'om_kpi_result', ['tenant_id', 'kpi_id', 'evaluated_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_kpi_result_tenant_id'), 'om_kpi_result', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_kpi_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_om_kpi_version_entity_version'),
    schema='ontology',
    comment='KPI 版本历史'
    )
    op.create_index(op.f('ix_ontology_om_kpi_version_entity_id'), 'om_kpi_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_kpi_version_tenant_id'), 'om_kpi_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_notification_template',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_om_notification_template_tenant_fqn'),
    schema='ontology',
    comment='通知模板实体'
    )
    op.create_index(op.f('ix_ontology_om_notification_template_deleted'), 'om_notification_template', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_notification_template_name'), 'om_notification_template', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_notification_template_tenant_id'), 'om_notification_template', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_notification_template_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_om_notification_template_version_entity_version'),
    schema='ontology',
    comment='通知模板版本历史'
    )
    op.create_index(op.f('ix_ontology_om_notification_template_version_entity_id'), 'om_notification_template_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_notification_template_version_tenant_id'), 'om_notification_template_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_pipeline_run',
    sa.Column('pipeline_fqn', sa.String(length=1024), nullable=False, comment='管线全限定名'),
    sa.Column('run_id', sa.String(length=64), nullable=False, comment='运行 ID'),
    sa.Column('status', sa.String(length=32), nullable=False, comment='运行状态'),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True, comment='开始时间'),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True, comment='结束时间'),
    sa.Column('log_ref', sa.String(length=512), nullable=True, comment='日志对象存储引用（MinIO object key）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'pipeline_fqn', 'run_id', name='uq_om_pipeline_run_run'),
    schema='ontology',
    comment='管线运行记录'
    )
    op.create_index('ix_om_pipeline_run_lookup', 'om_pipeline_run', ['tenant_id', 'pipeline_fqn', 'started_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_pipeline_run_tenant_id'), 'om_pipeline_run', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_profile',
    sa.Column('fqn', sa.String(length=1024), nullable=False, comment='画像对象全限定名'),
    sa.Column('column_name', sa.String(length=256), nullable=True, comment='列画像的列名（表/系统画像为空）'),
    sa.Column('profile_type', sa.String(length=32), nullable=False, comment='画像类型 table/column/system'),
    sa.Column('profiled_at', sa.DateTime(timezone=True), nullable=False, comment='画像时间戳'),
    sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='画像指标集'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='实体数据画像时序'
    )
    op.create_index('ix_om_profile_window', 'om_profile', ['tenant_id', 'profile_type', 'fqn', 'profiled_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_profile_tenant_id'), 'om_profile', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_report_data',
    sa.Column('report_data_type', sa.String(length=64), nullable=False, comment='报表类型'),
    sa.Column('data_date', sa.Date(), nullable=False, comment='快照日期'),
    sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='报表数据（聚合维度/度量）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'report_data_type', 'data_date', name='uq_om_report_data_date'),
    schema='ontology',
    comment='洞察报表数据快照'
    )
    op.create_index(op.f('ix_ontology_om_report_data_tenant_id'), 'om_report_data', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_sample_data',
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='实体类型'),
    sa.Column('entity_fqn', sa.String(length=1024), nullable=False, comment='实体全限定名'),
    sa.Column('rows', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='样本数据（columns + rows）'),
    sa.Column('sample_row_count', sa.Integer(), nullable=False, comment='样本行数'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_type', 'entity_fqn', name='uq_om_sample_data_entity'),
    schema='ontology',
    comment='实体样本数据'
    )
    op.create_index(op.f('ix_ontology_om_sample_data_tenant_id'), 'om_sample_data', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_task',
    sa.Column('name', sa.String(length=256), nullable=False, comment='任务名称（缺省自动生成）'),
    sa.Column('display_name', sa.String(length=256), nullable=True, comment='展示名'),
    sa.Column('description', sa.Text(), nullable=True, comment='任务说明'),
    sa.Column('category', sa.String(length=32), nullable=False, comment='Approval/DataAccess/MetadataUpdate/Incident/Review/Custom'),
    sa.Column('type', sa.String(length=64), nullable=False, comment='DescriptionUpdate/TagUpdate/RequestApproval/GlossaryApproval/Generic'),
    sa.Column('status', sa.String(length=32), nullable=False, comment='Open/Approved/Rejected/Completed/Cancelled'),
    sa.Column('priority', sa.String(length=16), nullable=False, comment='Critical/High/Medium/Low'),
    sa.Column('about', sa.String(length=2048), nullable=False, comment='OM entityLink'),
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='目标实体类型'),
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='目标实体 ID'),
    sa.Column('entity_fqn', sa.String(length=1024), nullable=False, comment='目标实体 FQN'),
    sa.Column('assignees', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='受派人引用 [{id,name}]'),
    sa.Column('assignee_ids', sa.ARRAY(sa.String(length=36)), nullable=False, comment='受派人 ID 反规范化（过滤索引列）'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='建议值（newValue/tags 等）'),
    sa.Column('resolution', postgresql.JSONB(astext_type=sa.Text()), nullable=True, comment='{type,resolvedBy,resolvedAt,comment}'),
    sa.Column('due_date', sa.DateTime(timezone=True), nullable=True, comment='截止时间'),
    sa.Column('comment_count', sa.Integer(), nullable=False, comment='任务评论数'),
    sa.Column('created_by', sa.String(length=256), nullable=False, comment='发起人（iam 用户 ID）'),
    sa.Column('updated_by', sa.String(length=256), nullable=True, comment='最近操作人'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='协作任务'
    )
    op.create_index('ix_om_task_assignees', 'om_task', ['assignee_ids'], unique=False, schema='ontology', postgresql_using='gin')
    op.create_index('ix_om_task_creator', 'om_task', ['tenant_id', 'created_by', 'created_at'], unique=False, schema='ontology')
    op.create_index('ix_om_task_entity', 'om_task', ['tenant_id', 'entity_type', 'entity_id'], unique=False, schema='ontology')
    op.create_index('ix_om_task_status', 'om_task', ['tenant_id', 'status', 'created_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_task_tenant_id'), 'om_task', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_task_automation_rule',
    sa.Column('name', sa.String(length=128), nullable=False, comment='规则名称'),
    sa.Column('description', sa.String(length=1024), nullable=True, comment='说明'),
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='触发实体类型（glossaryTerm 首期）'),
    sa.Column('change_types', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False, comment='触发变更类型 ["Created","Updated"]'),
    sa.Column('condition_filter', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False, comment='条件过滤（首期 payload 字段等值 {"field":"status","op":"eq","value":"Draft"}）'),
    sa.Column('task_type', sa.String(length=64), nullable=False, comment='任务类型（TaskType 子集，如 GlossaryApproval）'),
    sa.Column('assignee_strategy', sa.String(length=16), nullable=False, comment='受理人解析：reviewers | owner | fixed'),
    sa.Column('fixed_assignees', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False, comment='fixed 策略受理人 [{id,name}]'),
    sa.Column('enabled', sa.Boolean(), nullable=False, comment='规则开关'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'name', name='uq_om_task_automation_rule_tenant_name'),
    schema='ontology',
    comment='任务自动化规则'
    )
    op.create_index(op.f('ix_ontology_om_task_automation_rule_tenant_id'), 'om_task_automation_rule', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_task_comment',
    sa.Column('task_id', sa.String(length=36), nullable=False, comment='所属任务'),
    sa.Column('message', sa.Text(), nullable=False, comment='评论内容（Markdown）'),
    sa.Column('created_by', sa.String(length=256), nullable=False, comment='评论人（iam 用户 ID）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='任务评论'
    )
    op.create_index('ix_om_task_comment_task', 'om_task_comment', ['tenant_id', 'task_id', 'created_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_task_comment_tenant_id'), 'om_task_comment', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_task_form_field',
    sa.Column('task_type', sa.String(length=64), nullable=False, comment='适用任务类型（5 型）'),
    sa.Column('name', sa.String(length=128), nullable=False, comment='字段键名'),
    sa.Column('label', sa.String(length=256), nullable=False, comment='字段标签'),
    sa.Column('control', sa.String(length=32), nullable=False, comment='input/textarea/select/number/date/people'),
    sa.Column('required', sa.Boolean(), server_default=sa.text('false'), nullable=False, comment='是否必填'),
    sa.Column('options', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False, comment='select 选项 [{label,value}]'),
    sa.Column('sort_order', sa.Integer(), server_default='0', nullable=False, comment='排序号'),
    sa.Column('created_by', sa.String(length=256), nullable=True, comment='创建人'),
    sa.Column('updated_by', sa.String(length=256), nullable=True, comment='最近操作人'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='任务表单字段定义'
    )
    op.create_index('ix_om_task_form_field_type', 'om_task_form_field', ['tenant_id', 'task_type', 'sort_order'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_task_form_field_tenant_id'), 'om_task_form_field', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_term_relation_type',
    sa.Column('code', sa.String(length=64), nullable=False, comment='类型代码（relatedTo/synonymOf/.../自定义）'),
    sa.Column('display_name', sa.String(length=128), nullable=False, comment='展示名'),
    sa.Column('description', sa.String(length=1024), nullable=True, comment='说明'),
    sa.Column('inverse_code', sa.String(length=64), nullable=True, comment='逆关系类型 code（hypernymOf ↔ hyponymOf）'),
    sa.Column('rdf_predicate', sa.String(length=256), nullable=True, comment='RDF 谓词（SKOS 对齐）'),
    sa.Column('characteristics', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False, comment='特征（首期仅 {"symmetric": bool}）'),
    sa.Column('provider', sa.String(length=16), nullable=False, comment='system | user'),
    sa.Column('system_defined', sa.Boolean(), nullable=False, comment='内置类型保护标记（不可改删）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'code', name='uq_om_term_relation_type_tenant_code'),
    schema='ontology',
    comment='术语关系类型注册表'
    )
    op.create_index(op.f('ix_ontology_om_term_relation_type_tenant_id'), 'om_term_relation_type', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_test_case_result',
    sa.Column('case_fqn', sa.String(length=1024), nullable=False, comment='用例 FQN'),
    sa.Column('case_id', sa.String(length=36), nullable=True, comment='用例实体 ID'),
    sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False, comment='结果时间戳（唯一键一半）'),
    sa.Column('status', sa.String(length=32), nullable=False, comment='Success/Failed/Aborted'),
    sa.Column('result_data', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='结果详情'),
    sa.Column('tester', sa.String(length=256), nullable=True, comment='执行方标识'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'case_fqn', 'timestamp', name='uq_om_test_case_result_ts'),
    schema='ontology',
    comment='质量测试用例结果'
    )
    op.create_index('ix_om_test_case_result_lookup', 'om_test_case_result', ['tenant_id', 'case_fqn', 'timestamp'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_test_case_result_tenant_id'), 'om_test_case_result', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_test_definition',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_om_test_definition_tenant_fqn'),
    schema='ontology',
    comment='质量测试定义实体'
    )
    op.create_index(op.f('ix_ontology_om_test_definition_deleted'), 'om_test_definition', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_test_definition_name'), 'om_test_definition', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_test_definition_tenant_id'), 'om_test_definition', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_test_definition_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_om_test_definition_version_entity_version'),
    schema='ontology',
    comment='质量测试定义版本历史'
    )
    op.create_index(op.f('ix_ontology_om_test_definition_version_entity_id'), 'om_test_definition_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_test_definition_version_tenant_id'), 'om_test_definition_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_thread',
    sa.Column('type', sa.String(length=32), nullable=False, comment='Conversation/Announcement（预留）'),
    sa.Column('about', sa.String(length=2048), nullable=False, comment='OM entityLink'),
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='目标实体类型'),
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='目标实体 ID'),
    sa.Column('message', sa.Text(), nullable=False, comment='首帖内容（Markdown）'),
    sa.Column('posts_count', sa.Integer(), nullable=False, comment='帖子数（不含首帖）'),
    sa.Column('resolved', sa.Boolean(), nullable=False, comment='会话是否已收束'),
    sa.Column('reactions', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False, comment='线程级 reactions [{reactionType,user,reactedAt}]（019 补列）'),
    sa.Column('created_by', sa.String(length=256), nullable=False, comment='创建人（iam 用户 ID）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='实体会话线程'
    )
    op.create_index('ix_om_thread_entity', 'om_thread', ['tenant_id', 'entity_type', 'entity_id', 'created_at'], unique=False, schema='ontology')
    op.create_index('ix_om_thread_recent', 'om_thread', ['tenant_id', 'created_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_thread_tenant_id'), 'om_thread', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_thread_post',
    sa.Column('thread_id', sa.String(length=36), nullable=False, comment='所属线程'),
    sa.Column('message', sa.Text(), nullable=False, comment='帖子内容（Markdown）'),
    sa.Column('reactions', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='reactions 预留'),
    sa.Column('created_by', sa.String(length=256), nullable=False, comment='发帖人（iam 用户 ID）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    schema='ontology',
    comment='线程回帖'
    )
    op.create_index('ix_om_thread_post_thread', 'om_thread_post', ['tenant_id', 'thread_id', 'created_at'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_thread_post_tenant_id'), 'om_thread_post', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('om_web_analytic_event',
    sa.Column('user_id', sa.String(length=64), nullable=False, comment='用户 ID'),
    sa.Column('event_type', sa.String(length=32), nullable=False, comment='事件类型枚举'),
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='实体类型'),
    sa.Column('entity_fqn', sa.Text(), nullable=False, comment='实体 FQN'),
    sa.Column('event_ts', sa.DateTime(timezone=True), nullable=False, comment='事件时间（分钟桶截断）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'user_id', 'event_type', 'entity_type', 'entity_fqn', 'event_ts', name='uq_om_web_analytic_event_minute_bucket'),
    schema='ontology',
    comment='Web 使用分析事件'
    )
    op.create_index('ix_om_web_analytic_event_lookup', 'om_web_analytic_event', ['tenant_id', 'event_ts'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_om_web_analytic_event_tenant_id'), 'om_web_analytic_event', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('service_entity',
    sa.Column('entity_type', sa.String(length=64), nullable=False, comment='服务实体类型（OM entityType）'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_type', 'fully_qualified_name', name='uq_service_entity_tenant_type_fqn'),
    schema='ontology',
    comment='数据源服务实体'
    )
    op.create_index(op.f('ix_ontology_service_entity_deleted'), 'service_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_service_entity_entity_type'), 'service_entity', ['entity_type'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_service_entity_name'), 'service_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_service_entity_tenant_id'), 'service_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('service_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_service_entity_version_entity_version'),
    schema='ontology',
    comment='服务版本历史'
    )
    op.create_index(op.f('ix_ontology_service_entity_version_entity_id'), 'service_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_service_entity_version_tenant_id'), 'service_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('table_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_table_entity_tenant_fqn'),
    schema='ontology',
    comment='数据表实体'
    )
    op.create_index(op.f('ix_ontology_table_entity_deleted'), 'table_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_table_entity_name'), 'table_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_table_entity_tenant_id'), 'table_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('table_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_table_entity_version_entity_version'),
    schema='ontology',
    comment='数据表版本历史'
    )
    op.create_index(op.f('ix_ontology_table_entity_version_entity_id'), 'table_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_table_entity_version_tenant_id'), 'table_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('tag_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_tag_entity_tenant_fqn'),
    schema='ontology',
    comment='标签实体'
    )
    op.create_index(op.f('ix_ontology_tag_entity_deleted'), 'tag_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_tag_entity_name'), 'tag_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_tag_entity_tenant_id'), 'tag_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('tag_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_tag_entity_version_entity_version'),
    schema='ontology',
    comment='标签版本历史'
    )
    op.create_index(op.f('ix_ontology_tag_entity_version_entity_id'), 'tag_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_tag_entity_version_tenant_id'), 'tag_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('test_case_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_test_case_entity_tenant_fqn'),
    schema='ontology',
    comment='测试用例实体'
    )
    op.create_index(op.f('ix_ontology_test_case_entity_deleted'), 'test_case_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_test_case_entity_name'), 'test_case_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_test_case_entity_tenant_id'), 'test_case_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('test_case_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_test_case_entity_version_entity_version'),
    schema='ontology',
    comment='测试用例版本历史'
    )
    op.create_index(op.f('ix_ontology_test_case_entity_version_entity_id'), 'test_case_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_test_case_entity_version_tenant_id'), 'test_case_entity_version', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('test_suite_entity',
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（. 分隔层级）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='OM 小数版本序列'),
    sa.Column('deleted', sa.Boolean(), nullable=False, comment='软删标记'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='OM json 列等价（实体完整 JSON）'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'fully_qualified_name', name='uq_test_suite_entity_tenant_fqn'),
    schema='ontology',
    comment='测试套件实体'
    )
    op.create_index(op.f('ix_ontology_test_suite_entity_deleted'), 'test_suite_entity', ['deleted'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_test_suite_entity_name'), 'test_suite_entity', ['name'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_test_suite_entity_tenant_id'), 'test_suite_entity', ['tenant_id'], unique=False, schema='ontology')
    op.create_table('test_suite_entity_version',
    sa.Column('entity_id', sa.String(length=36), nullable=False, comment='实体 ID'),
    sa.Column('name', sa.String(length=256), nullable=False, comment='实体名称（快照）'),
    sa.Column('fully_qualified_name', sa.String(length=1024), nullable=False, comment='全限定名（快照）'),
    sa.Column('version', sa.Numeric(precision=10, scale=3), nullable=False, comment='该快照的版本号'),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False, comment='该版本实体完整 JSON 快照'),
    sa.Column('id', sa.String(length=36), nullable=False, comment='主键ID'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
    sa.Column('tenant_id', sa.String(length=36), nullable=False, comment='租户ID'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('tenant_id', 'entity_id', 'version', name='uq_test_suite_entity_version_entity_version'),
    schema='ontology',
    comment='测试套件版本历史'
    )
    op.create_index(op.f('ix_ontology_test_suite_entity_version_entity_id'), 'test_suite_entity_version', ['entity_id'], unique=False, schema='ontology')
    op.create_index(op.f('ix_ontology_test_suite_entity_version_tenant_id'), 'test_suite_entity_version', ['tenant_id'], unique=False, schema='ontology')
    # ### end Alembic commands ###


def downgrade() -> None:
    # 回滚即摘除模块数据（design.md 迁移计划：drop schema 前需自行导出元数据）
    op.execute(f"DROP SCHEMA IF EXISTS {MODULE_SCHEMA} CASCADE")
