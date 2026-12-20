"""遗留采集五表清理（MI 底座化批 B3 对偶迁移）

mi 002 已将五表迁至 metadata_ingestion schema（或全新库由 mi 建表）；
本迁移仅在「ontology schema 仍有同名表且 metadata_ingestion 已有同名表」
时删除 ontology 侧遗留副本——全新库路径下 ontology 001 仍会建五张空表，
由本迁移摘除。

Revision ID: 004_drop_legacy_ingestion_tables
Revises: 003_mapping_governance
Create Date: 2026-12-18
"""
from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

revision: str = "004_drop_legacy_ingestion_tables"
down_revision: str | None = "003_mapping_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODULE_SCHEMA = "metadata_ingestion"
LEGACY_SCHEMA = "ontology"

TABLES = (
    "service_entity",
    "service_entity_version",
    "ingestion_pipeline_entity",
    "ingestion_pipeline_entity_version",
    "om_pipeline_run",
)


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)
    ontology_tables = set(inspector.get_table_names(schema=LEGACY_SCHEMA))
    mi_tables = set(inspector.get_table_names(schema=MODULE_SCHEMA))
    for table in TABLES:
        if table in ontology_tables and table in mi_tables:
            op.execute(f"DROP TABLE IF EXISTS {LEGACY_SCHEMA}.{table} CASCADE")


def downgrade() -> None:
    # 回滚不重建：遗留表本就为空（数据已随 mi 002 迁移）；如需回滚整体
    # 库结构，回退 mi 002 即反向 SET SCHEMA 恢复 ontology 归属
    pass
