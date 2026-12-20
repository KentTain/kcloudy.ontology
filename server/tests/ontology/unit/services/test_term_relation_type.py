"""术语关系类型注册表单元测试（C14 design D2）

三路径（列表/创建/删除）+ 校验兜底 + 种子惰性物化 + 租户上下文落位。
"""

from unittest.mock import AsyncMock, MagicMock, call

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.models.glossary import (
    SEED_RELATION_TYPE_ROWS,
    SYSTEM_RELATION_TYPE_CODES,
    TermRelationType,
)
from ontology.services.glossary import term_relation_type_service as trt_module
from ontology.services.glossary.term_relation_type_service import term_relation_type_service


def _row(
    *,
    code: str = "relatedTo",
    display_name: str | None = None,
    provider: str = "system",
    system_defined: bool = True,
) -> TermRelationType:
    return TermRelationType(
        code=code,
        display_name=display_name or code,
        inverse_code=code,
        characteristics={"symmetric": True},
        provider=provider,
        system_defined=system_defined,
        tenant_id="t1",
    )


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


def _session():
    session = AsyncMock()
    session.info = {}
    return session


def _execute_result(rows):
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


@pytest.mark.unit
class TestListTypes:
    async def test_list_returns_rows_with_usage(self, monkeypatch):
        row = _row(code="relatedTo")
        custom = _row(code="worksIn", provider="user", system_defined=False)
        session = _session()
        session.execute.return_value = _execute_result([row, custom])

        async def fake_usage(inner):
            return {"relatedTo": 3}

        monkeypatch.setattr(term_relation_type_service, "ensure_system_types", AsyncMock())
        monkeypatch.setattr(term_relation_type_service, "_usage_by_code", fake_usage)

        items = await term_relation_type_service.list_types(session)
        assert [item["code"] for item in items] == ["relatedTo", "worksIn"]
        assert items[0]["usageCount"] == 3
        assert items[1]["usageCount"] == 0
        # camelCase 出站契约键
        assert items[0]["systemDefined"] is True
        assert items[0]["rdfPredicate"] is not None or "rdfPredicate" in items[0]
        assert set(items[0]) >= {
            "id", "code", "displayName", "description", "inverse",
            "rdfPredicate", "characteristics", "provider", "systemDefined", "usageCount",
        }

    async def test_list_materializes_system_seeds_first(self, monkeypatch):
        """列表入口先惰性物化系统种子（非默认租户首次访问）"""
        ensured = AsyncMock()
        monkeypatch.setattr(task_service := term_relation_type_service, "ensure_system_types", ensured)
        session = _session()
        session.execute.return_value = _execute_result([])
        monkeypatch.setattr(
            task_service, "_usage_by_code", AsyncMock(return_value={})
        )
        await task_service.list_types(session)
        ensured.assert_awaited_once()


@pytest.mark.unit
class TestEnsureSystemTypes:
    async def test_inserts_only_missing_seeds(self):
        session = _session()
        # 第一次 execute：存量 ORM 行查询（只有 relatedTo，文案已对齐种子）；第二次：insert
        session.execute.side_effect = [
            _execute_result([_row(code="relatedTo", display_name="相关")]),
            MagicMock(),
        ]
        await term_relation_type_service.ensure_system_types(session)
        assert session.execute.await_count == 2
        insert_stmt = session.execute.await_args_list[1].args[0]
        # 缺 4 类种子各一行
        compiled = str(insert_stmt)
        assert "om_term_relation_type" in compiled
        assert "ON CONFLICT" in compiled.upper() or "on conflict" in compiled

    async def test_noop_when_all_present(self):
        session = _session()
        session.execute.return_value = _execute_result(
            [_row(code=seed["code"], display_name=seed["display_name"]) for seed in SEED_RELATION_TYPE_ROWS]
        )
        await term_relation_type_service.ensure_system_types(session)
        # 种子行齐且文案一致：只执行存量查询，不 insert、不同步改名
        assert session.execute.await_count == 1

    async def test_syncs_stale_display_names_to_seed(self):
        """存量系统行 display_name 偏离种子（历史英文文案）→ 行属性赋值走单元工作同步"""
        session = _session()
        stale_rows = [_row(code="relatedTo", display_name="Related To"), _row(code="synonymOf", display_name="Synonym Of")]
        fresh_rows = [
            _row(code=seed["code"], display_name=seed["display_name"])
            for seed in SEED_RELATION_TYPE_ROWS[2:]
        ]
        session.execute.return_value = _execute_result(stale_rows + fresh_rows)
        await term_relation_type_service.ensure_system_types(session)
        # 行齐无缺失：仅存量查询一次，同步走 ORM 属性赋值（无第二次 execute）
        assert session.execute.await_count == 1
        assert stale_rows[0].display_name == "相关"
        assert stale_rows[1].display_name == "同义词"
        # 已是种子文案的行不动
        for row in fresh_rows:
            assert row.display_name == row.display_name  # 属性未被改写为其他值
            seed_name = next(s["display_name"] for s in SEED_RELATION_TYPE_ROWS if s["code"] == row.code)
            assert row.display_name == seed_name


@pytest.mark.unit
class TestCreateType:
    async def test_create_user_provider_row(self):
        session = _session()
        session.scalar.return_value = None  # 无冲突
        added: list[TermRelationType] = []
        session.add = MagicMock(side_effect=added.append)

        row = await term_relation_type_service.create_type(
            session,
            code="worksIn",
            display_name="Works In",
            description="岗位归属",
            inverse=None,
            rdf_predicate="http://example.org/worksIn",
            characteristics={"symmetric": False},
        )
        assert row.provider == "user"
        assert row.system_defined is False
        assert row.tenant_id == "t1"
        assert added == [row]

    async def test_create_conflict_raises_409(self):
        session = _session()
        session.scalar.return_value = _row(code="relatedTo")
        with pytest.raises(EntityConflictError):
            await term_relation_type_service.create_type(
                session, code="relatedTo", display_name="dup"
            )

    async def test_create_requires_code_and_display_name(self):
        session = _session()
        with pytest.raises(EntityValidationError):
            await term_relation_type_service.create_type(session, code="", display_name="x")
        with pytest.raises(EntityValidationError):
            await term_relation_type_service.create_type(session, code="ok", display_name=" ")

    async def test_create_rejects_unknown_characteristic_key(self):
        session = _session()
        with pytest.raises(EntityValidationError):
            await term_relation_type_service.create_type(
                session,
                code="ok",
                display_name="OK",
                characteristics={"transitive": True},
            )


@pytest.mark.unit
class TestDeleteType:
    async def test_delete_missing_raises_404(self):
        session = _session()
        session.scalar.return_value = None
        with pytest.raises(EntityNotFoundError):
            await term_relation_type_service.delete_type(session, "ghost")

    async def test_delete_system_defined_raises_400(self):
        session = _session()
        session.scalar.return_value = _row(code="hypernymOf")
        with pytest.raises(EntityValidationError):
            await term_relation_type_service.delete_type(session, "hypernymOf")

    async def test_delete_in_use_raises_409(self, monkeypatch):
        session = _session()
        session.scalar.return_value = _row(
            code="worksIn", provider="user", system_defined=False
        )
        monkeypatch.setattr(
            term_relation_type_service,
            "_usage_by_code",
            AsyncMock(return_value={"worksIn": 2}),
        )
        with pytest.raises(EntityConflictError):
            await term_relation_type_service.delete_type(session, "worksIn")

    async def test_delete_unused_user_type_ok(self, monkeypatch):
        session = _session()
        row = _row(code="worksIn", provider="user", system_defined=False)
        session.scalar.return_value = row
        monkeypatch.setattr(
            term_relation_type_service,
            "_usage_by_code",
            AsyncMock(return_value={}),
        )
        await term_relation_type_service.delete_type(session, "worksIn")
        session.delete.assert_awaited_once_with(row)


@pytest.mark.unit
class TestRegistration:
    async def test_registered_row_valid(self):
        session = _session()
        session.scalar.return_value = "some-id"
        assert await term_relation_type_service.is_registered(session, "worksIn") is True

    async def test_seed_codes_fallback_when_row_missing(self):
        """系统 5 类兜底：种子未物化租户旧 code 向后兼容"""
        session = _session()
        session.scalar.return_value = None
        for code in SYSTEM_RELATION_TYPE_CODES:
            assert await term_relation_type_service.is_registered(session, code) is True

    async def test_unregistered_custom_code_rejected(self):
        session = _session()
        session.scalar.return_value = None
        assert await term_relation_type_service.is_registered(session, "worksIn") is False

    async def test_registered_codes_union_registry_and_seeds(self):
        session = _session()
        session.execute.return_value = _execute_result(["worksIn"])
        codes = await term_relation_type_service.registered_codes(session)
        assert codes == {"worksIn", *SYSTEM_RELATION_TYPE_CODES}

    def test_seed_rows_cover_system_codes(self):
        """种子行与系统 code 集合一一对应（迁移与运行时同口径）"""
        assert {row["code"] for row in SEED_RELATION_TYPE_ROWS} == set(
            SYSTEM_RELATION_TYPE_CODES
        )
