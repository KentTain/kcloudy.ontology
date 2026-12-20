"""profiler 抓取面（读/写）单元测试（INGESTION 缺失项补齐批 F）

读面：资产族 `asset_tree_filter` 解析器的 database 作用域与 regex 过滤
（vendor DatabaseFetcherStrategy 表枚举双参 + RegexFilter 服务端语义）；
写面：`PUT /tables/{id}/tableProfile` 的 CreateTableProfileRequest 分解。
"""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from ontology.controllers.entity import asset_data_plane_controller as adpc
from ontology.entities import ASSET_SPECS
from ontology.entities.list_filters import asset_tree_filter
from framework.entity.controller_factory import EntityListFilter


async def _sql(spec, **kwargs):
    base = dict(
        glossary=None,
        glossary_fqn=None,
        direct_children_of=None,
        q=None,
        entity_status=None,
        parent=None,
    )
    conditions = await asset_tree_filter(
        None, spec, EntityListFilter(**{**base, **kwargs})
    )
    assert conditions, "预期产生过滤条件"
    statement = select(spec.model.id).where(*conditions)
    return " ".join(
        str(statement.compile(compile_kwargs={"literal_binds": True})).split()
    ).lower()


@pytest.mark.unit
class TestAssetFetchReadFace:
    """资产列表端点新增抓取参数的 SQL 语义（compiler 断言，不触库）"""

    TABLE = ASSET_SPECS["table"]

    async def test_service_keeps_direct_children_semantics(self):
        """无 database 参数时保持「直接子级」既有语义（排除孙辈）"""
        sql = await _sql(self.TABLE, service="svc")
        assert "like 'svc.%'" in sql
        assert "not" in sql and "'svc.%.%'" in sql

    async def test_database_scopes_to_all_descendants(self):
        """database 参数存在时改为库下全量后代（vendor service+database 双参
        抓表语义），取代直接子级排除——直接子级过滤会把 4 段表静默清零"""
        sql = await _sql(self.TABLE, service="svc", database="svc.db")
        assert "like 'svc.db.%'" in sql
        assert "not" not in sql

    async def test_table_regex_include_matches_name(self):
        """regexMode=include（缺省同义）保留命中，按名列匹配"""
        sql = await _sql(self.TABLE, table_regex="fact.*", regex_mode="include")
        assert "name ~ 'fact.*'" in sql
        assert "not" not in sql

    async def test_table_regex_exclude_negates(self):
        """regexMode=exclude 剔除命中（NOT ~）"""
        sql = await _sql(self.TABLE, table_regex="tmp.*", regex_mode="exclude")
        assert "not" in sql and "~ 'tmp.*'" in sql

    async def test_regex_filter_by_fqn_switches_target(self):
        """regexFilterByFqn=true 按 FQN 列匹配（vendor useFqnForFiltering）"""
        sql = await _sql(self.TABLE, table_regex="fact.*", regex_filter_by_fqn="true")
        assert "fully_qualified_name ~ 'fact.*'" in sql

    async def test_schema_regex_targets_third_fqn_segment(self):
        """databaseSchemaRegex 对 table 取 FQN 第 3 段（归属 schema 名）"""
        sql = await _sql(self.TABLE, schema_regex="dim.*")
        assert "split_part" in sql and "'dim.*'" in sql

    async def test_schema_regex_fqn_filter_targets_schema_fqn(self):
        """FQN 过滤时 schema 目标 = 前三段（schema FQN，concat）"""
        sql = await _sql(self.TABLE, schema_regex="dim.*", regex_filter_by_fqn="true")
        assert "concat" in sql and "'dim.*'" in sql

    async def test_database_regex_on_database_entity(self):
        """databaseRegex 对 database 实体按名/FQN 匹配（vendor 库过滤）"""
        sql = await _sql(ASSET_SPECS["database"], database_regex="sales.*")
        assert "name ~ 'sales.*'" in sql

    async def test_schema_entity_regex_targets_own_name(self):
        """databaseSchema 实体自身的 schema regex 按名匹配（无 split_part）"""
        sql = await _sql(ASSET_SPECS["databaseSchema"], schema_regex="dim.*")
        assert "name ~ 'dim.*'" in sql
        assert "split_part" not in sql


@pytest.mark.unit
class TestTableProfileWriteFace:
    """ometa ingest_profile_data 写面：CreateTableProfileRequest 三键分解
    落 om_profile（table/column/system 三类行，epoch 毫秒 → datetime）"""

    BODY = {
        "tableProfile": {"timestamp": 1700000000000, "rowCount": 42, "columnCount": 3},
        "columnProfile": [
            {"name": "id", "timestamp": 1700000000000, "distinctCount": 42},
            {"name": "region", "timestamp": 1700000000001, "uniqueCount": 5},
        ],
        "systemProfile": [
            {"timestamp": 1700000000002, "operation": "CREATE", "rowsAffected": 7}
        ],
    }

    async def test_put_table_profile_decomposes_request(self, monkeypatch):
        entity = SimpleNamespace(fully_qualified_name="svc.db.sch.tbl", id="t1")
        monkeypatch.setattr(
            adpc, "_resolve_table", AsyncMock(return_value=entity)
        )
        add_mock = AsyncMock()
        monkeypatch.setattr(adpc.profile_store, "add", add_mock)
        monkeypatch.setattr(adpc, "entity_to_om_dict", lambda e: {"id": "t1"})

        result = await adpc.put_table_profile(
            "t1", body=dict(self.BODY), session=AsyncMock()
        )

        assert result == {"id": "t1"}
        assert add_mock.await_count == 4
        calls = add_mock.await_args_list

        table_call = calls[0].kwargs
        assert table_call["profile_type"] == "table"
        assert table_call["fqn"] == "svc.db.sch.tbl"
        assert "column_name" not in table_call
        assert table_call["profiled_at"] == datetime.fromtimestamp(
            1700000000000 / 1000, tz=timezone.utc
        )
        assert table_call["metrics"] == {"rowCount": 42, "columnCount": 3}

        first_column = calls[1].kwargs
        assert first_column["profile_type"] == "column"
        assert first_column["column_name"] == "id"
        assert first_column["metrics"] == {"distinctCount": 42}

        second_column = calls[2].kwargs
        assert second_column["column_name"] == "region"
        assert second_column["profiled_at"] == datetime.fromtimestamp(
            1700000000001 / 1000, tz=timezone.utc
        )

        system_call = calls[3].kwargs
        assert system_call["profile_type"] == "system"
        assert "column_name" not in system_call
        # operation/rowsAffected 保留在 metrics，timestamp 剥除
        assert system_call["metrics"] == {"operation": "CREATE", "rowsAffected": 7}

    async def test_put_table_profile_minimal_request(self, monkeypatch):
        """仅 tableProfile（无 columnProfile/systemProfile）只落一行；空 metrics
        与缺 timestamp（now 兜底）不炸"""
        entity = SimpleNamespace(fully_qualified_name="svc.db.sch.tbl", id="t1")
        monkeypatch.setattr(
            adpc, "_resolve_table", AsyncMock(return_value=entity)
        )
        add_mock = AsyncMock()
        monkeypatch.setattr(adpc.profile_store, "add", add_mock)
        monkeypatch.setattr(adpc, "entity_to_om_dict", lambda e: {"id": "t1"})

        await adpc.put_table_profile(
            "t1", body={"tableProfile": {"timestamp": 1700000000000}}, session=AsyncMock()
        )
        assert add_mock.await_count == 1
        assert add_mock.await_args.kwargs["metrics"] == {}

        add_mock.reset_mock()
        await adpc.put_table_profile("t1", body={}, session=AsyncMock())
        assert add_mock.await_count == 1
        assert add_mock.await_args.kwargs["metrics"] == {}
        assert add_mock.await_args.kwargs["profiled_at"].tzinfo is not None
