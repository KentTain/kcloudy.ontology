"""本体包服务单元测试（C14 任务 3.2）

校验行级错误/结构快失败/dryRun/安装 409/404/原子回滚（行级明细）。
真库安装产物与租户隔离见集成测试 test_glossary_pack_integration.py。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.services.glossary import glossary_pack_service as gps_module
from ontology.glossary_pack_registry import HR_OPEN_PACK
from ontology.services.classification.tag_application_service import tag_application_service
from ontology.services.glossary.glossary_pack_service import (
    MAX_PACK_TERMS,
    glossary_pack_service,
)


def _session():
    session = AsyncMock()
    session.info = {}
    return session


def _term(name: str, parent: str | None = None, relations=None) -> dict:
    return {
        "name": name,
        "displayName": name,
        "description": None,
        "synonyms": [],
        "parent": parent,
        "relations": relations or [],
    }


def _pack(terms=None) -> dict:
    return {
        "name": "custom-pack",
        "displayName": "Custom Pack",
        "description": "测试包",
        "terms": terms
        if terms is not None
        else [
            _term("A"),
            _term("B", parent="A", relations=[{"to": "A", "relationType": "relatedTo"}]),
        ],
    }


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture
def registry_codes(monkeypatch):
    codes = {"relatedTo", "synonymOf", "antonymOf", "hypernymOf", "hyponymOf"}
    monkeypatch.setattr(
        gps_module.term_relation_type_service,
        "registered_codes",
        AsyncMock(return_value=codes),
    )
    return codes


@pytest.mark.unit
class TestValidatePack:
    def test_valid_pack_no_errors(self):
        errors = glossary_pack_service.validate_pack(
            _pack(), {"relatedTo", "synonymOf"}
        )
        assert errors == []

    def test_unknown_relation_type_row_error(self):
        pack = _pack([_term("A"), _term("B", relations=[{"to": "A", "relationType": "worksIn"}])])
        errors = glossary_pack_service.validate_pack(pack, {"relatedTo"})
        assert errors
        assert errors[0]["field"] == "relations.relationType"
        assert "worksIn" in errors[0]["message"]

    def test_missing_parent_row_error(self):
        pack = _pack([_term("A"), _term("B", parent="Ghost")])
        errors = glossary_pack_service.validate_pack(pack, set())
        assert any(item["field"] == "parent" and "Ghost" in item["message"] for item in errors)

    def test_missing_name_row_error(self):
        pack = _pack([{"displayName": "无名"}])
        errors = glossary_pack_service.validate_pack(pack, set())
        assert any(item["field"] == "name" and item["message"] == "术语 name 缺失" for item in errors)

    def test_duplicate_names(self):
        pack = _pack([_term("A"), _term("A")])
        errors = glossary_pack_service.validate_pack(pack, set())
        assert any(item["message"] == "术语名重复" for item in errors)

    def test_self_relation_rejected(self):
        pack = _pack([_term("A", relations=[{"to": "A", "relationType": "relatedTo"}])])
        errors = glossary_pack_service.validate_pack(pack, {"relatedTo"})
        assert any(item["field"] == "relations.to" for item in errors)

    def test_parent_cycle_detected(self):
        pack = _pack([_term("A", parent="B"), _term("B", parent="A")])
        errors = glossary_pack_service.validate_pack(pack, set())
        assert any(item["message"] == "parent 链成环" for item in errors)


@pytest.mark.unit
class TestUploadShape:
    async def test_missing_terms_rejected_before_import(self):
        with pytest.raises(EntityValidationError, match="terms"):
            await glossary_pack_service.upload(_session(), {"name": "x", "displayName": "x", "description": "x"}, dry_run=True)

    async def test_missing_required_keys(self):
        for key in ("name", "displayName", "description"):
            pack = _pack()
            pack.pop(key)
            with pytest.raises(EntityValidationError, match=key):
                await glossary_pack_service.upload(_session(), pack, dry_run=True)

    async def test_terms_over_limit_rejected(self):
        pack = _pack([_term(f"T{i}") for i in range(MAX_PACK_TERMS + 1)])
        with pytest.raises(EntityValidationError, match="超限"):
            await glossary_pack_service.upload(_session(), pack, dry_run=True)


@pytest.mark.unit
class TestUploadDryRun:
    async def test_dry_run_valid_returns_counts_no_writes(self, registry_codes, monkeypatch):
        create_glossary = AsyncMock()
        monkeypatch.setattr(
            gps_module.EntityRepository, "create", create_glossary
        )
        result = await glossary_pack_service.upload(_session(), _pack(), dry_run=True)
        assert result == {
            "dryRun": True,
            "valid": True,
            "errors": [],
            "termCount": 2,
            "relationCount": 1,
        }
        create_glossary.assert_not_called()

    async def test_dry_run_invalid_reports_row_errors_no_writes(self, registry_codes, monkeypatch):
        create_glossary = AsyncMock()
        monkeypatch.setattr(gps_module.EntityRepository, "create", create_glossary)
        pack = _pack([_term("A"), _term("B", parent="Ghost")])
        with pytest.raises(EntityValidationError) as exc:
            await glossary_pack_service.upload(_session(), pack, dry_run=True)
        assert "Ghost" in str(exc.value)
        create_glossary.assert_not_called()


@pytest.mark.unit
class TestInstall:
    async def test_unknown_pack_404(self):
        with pytest.raises(EntityNotFoundError):
            await glossary_pack_service.install(_session(), "no-such-pack")

    async def test_target_conflict_409_zero_writes(self, registry_codes, monkeypatch):
        existing = SimpleNamespace(deleted=False)
        get_by_fqn = AsyncMock(return_value=existing)
        monkeypatch.setattr(
            glossary_pack_service.glossary_repository, "get_by_fqn", get_by_fqn
        )
        create = AsyncMock()
        monkeypatch.setattr(gps_module.EntityRepository, "create", create)
        with pytest.raises(EntityConflictError):
            await glossary_pack_service.install(_session(), "hr-open")
        create.assert_not_called()

    async def test_install_success_stats(self, registry_codes, monkeypatch):
        monkeypatch.setattr(
            glossary_pack_service.glossary_repository,
            "get_by_fqn",
            AsyncMock(return_value=None),
        )
        monkeypatch.setattr(gps_module.EntityRepository, "create", AsyncMock())

        async def fake_create_term(session, body):
            parent_ref = body.get("parent")
            base = parent_ref["fullyQualifiedName"] if parent_ref else body["glossary"]
            return SimpleNamespace(
                id=f"id-{body['name']}",
                name=body["name"],
                fully_qualified_name=f"{base}.{body['name']}",
            )

        monkeypatch.setattr(
            gps_module.glossary_term_service, "create_term", fake_create_term
        )
        add_relation = AsyncMock(return_value=None)
        monkeypatch.setattr(gps_module.term_relation_service, "add_relation", add_relation)
        # 打标副作用：glossary + 全部术语各一次
        apply_tag = AsyncMock()
        monkeypatch.setattr(tag_application_service, "apply_tag", apply_tag)
        # 挂表副作用：按入参 FQN 生成表行（payload 空 → 全部 append）
        get_by_fqns = AsyncMock(
            side_effect=lambda session, fqns: [
                SimpleNamespace(id=f"tbl-{fqn}", fully_qualified_name=fqn, payload={})
                for fqn in fqns
            ]
        )
        monkeypatch.setattr(gps_module.EntityRepository, "get_by_fqns", get_by_fqns)
        update_entity = AsyncMock()
        monkeypatch.setattr(gps_module.EntityRepository, "update_entity", update_entity)

        result = await glossary_pack_service.install(_session(), "hr-open")
        assert result["glossary"] == "hr-open"
        assert result["termsCreated"] == len(HR_OPEN_PACK["terms"]) == 24
        # 2026-11-04 六域重排：4 条族内 relatedTo typed 边
        assert result["relationsCreated"] == 4
        assert add_relation.await_count == 4
        assert apply_tag.await_count == 1 + len(HR_OPEN_PACK["terms"])
        # 挂表：20 张目标表（payroll/leave/approval 三术语各挂 2 表）
        assert update_entity.await_count == 20

    async def test_import_failure_rolls_back_with_row_detail(self, registry_codes, monkeypatch):
        """原子导入：任一术语失败抛行级 400，整体由会话事务回滚（不 commit）"""
        monkeypatch.setattr(
            glossary_pack_service.glossary_repository,
            "get_by_fqn",
            AsyncMock(return_value=None),
        )
        monkeypatch.setattr(gps_module.EntityRepository, "create", AsyncMock())
        add_relation = AsyncMock()
        monkeypatch.setattr(gps_module.term_relation_service, "add_relation", add_relation)

        async def failing_create_term(session, body):
            if body["name"] == "Employee":
                raise RuntimeError("父术语不存在")
            parent_ref = body.get("parent")
            base = parent_ref["fullyQualifiedName"] if parent_ref else body["glossary"]
            return SimpleNamespace(
                id=f"id-{body['name']}",
                fully_qualified_name=f"{base}.{body['name']}",
            )

        monkeypatch.setattr(
            gps_module.glossary_term_service, "create_term", failing_create_term
        )
        session = _session()
        with pytest.raises(EntityValidationError, match="Employee"):
            await glossary_pack_service.install(session, "hr-open")
        add_relation.assert_not_called()
        session.commit.assert_not_called()

    async def test_topo_order_decouples_declaration_order(self, registry_codes, monkeypatch):
        """上传包子项先于父项声明也可导入（拓扑排序消除顺序依赖）"""
        monkeypatch.setattr(
            glossary_pack_service.glossary_repository,
            "get_by_fqn",
            AsyncMock(return_value=None),
        )
        monkeypatch.setattr(gps_module.EntityRepository, "create", AsyncMock())
        created: list[str] = []

        async def fake_create_term(session, body):
            created.append(body["name"])
            parent_ref = body.get("parent")
            base = parent_ref["fullyQualifiedName"] if parent_ref else body["glossary"]
            return SimpleNamespace(
                id=f"id-{body['name']}",
                fully_qualified_name=f"{base}.{body['name']}",
            )

        monkeypatch.setattr(
            gps_module.glossary_term_service, "create_term", fake_create_term
        )
        monkeypatch.setattr(
            gps_module.term_relation_service, "add_relation", AsyncMock()
        )
        pack = _pack([_term("Child", parent="Parent"), _term("Parent")])
        await glossary_pack_service.upload(_session(), pack, dry_run=False)
        assert created.index("Parent") < created.index("Child")

    async def test_deep_chain_parent_ref_uses_landed_fqn(self, registry_codes, monkeypatch):
        """回归（isa-95 五级链触发）：非根 parent 的引用须用父项已落 FQN 拼派，
        而非恒 `{glossary}.{parent}`——否则第三层起 404 父术语不存在"""
        monkeypatch.setattr(
            glossary_pack_service.glossary_repository,
            "get_by_fqn",
            AsyncMock(return_value=None),
        )
        monkeypatch.setattr(gps_module.EntityRepository, "create", AsyncMock())
        parent_refs: list[str | None] = []

        async def fake_create_term(session, body):
            parent_ref = body.get("parent")
            parent_refs.append(parent_ref["fullyQualifiedName"] if parent_ref else None)
            base = parent_ref["fullyQualifiedName"] if parent_ref else body["glossary"]
            return SimpleNamespace(
                id=f"id-{body['name']}",
                fully_qualified_name=f"{base}.{body['name']}",
            )

        monkeypatch.setattr(
            gps_module.glossary_term_service, "create_term", fake_create_term
        )
        monkeypatch.setattr(
            gps_module.term_relation_service, "add_relation", AsyncMock()
        )
        pack = _pack(
            [
                _term("Top"),
                _term("Mid", parent="Top"),
                _term("Leaf", parent="Mid"),
            ]
        )
        await glossary_pack_service.upload(_session(), pack, dry_run=False)
        assert parent_refs == [None, "custom-pack.Top", "custom-pack.Top.Mid"]

    # ── 术语挂表（tables 声明键；hr-open 2026-11-04 安装联动）────────────

    def _table_linked_pack(self) -> dict:
        pack = _pack([_term("员工", relations=[]), _term("职位")])
        pack["terms"][0]["tables"] = ["hr-pg.ai_platform.hr.employees"]
        return pack

    async def _run_upload(self, monkeypatch, table_payload: dict):
        monkeypatch.setattr(
            glossary_pack_service.glossary_repository,
            "get_by_fqn",
            AsyncMock(return_value=None),
        )
        monkeypatch.setattr(gps_module.EntityRepository, "create", AsyncMock())

        async def fake_create_term(session, body):
            return SimpleNamespace(
                id=f"id-{body['name']}",
                fully_qualified_name=f"custom-pack.{body['name']}",
            )

        monkeypatch.setattr(
            gps_module.glossary_term_service, "create_term", fake_create_term
        )
        monkeypatch.setattr(gps_module.term_relation_service, "add_relation", AsyncMock())
        monkeypatch.setattr(tag_application_service, "apply_tag", AsyncMock())

        updated_payload: dict = {}

        async def fake_get_by_fqns(self, session, fqns):
            if not table_payload.get("found"):
                return []
            return [
                SimpleNamespace(
                    id=f"tbl-{fqn}", fully_qualified_name=fqn, payload=table_payload.get(fqn, {})
                )
                for fqn in fqns
            ]

        monkeypatch.setattr(gps_module.EntityRepository, "get_by_fqns", fake_get_by_fqns)

        async def fake_update_entity(self, session, entity_id, *, payload):
            updated_payload[entity_id] = payload

        monkeypatch.setattr(gps_module.EntityRepository, "update_entity", fake_update_entity)
        await glossary_pack_service.upload(_session(), self._table_linked_pack(), dry_run=False)
        return updated_payload

    async def test_table_link_writes_terms_reference(self, registry_codes, monkeypatch):
        """术语 tables 键 → 表 payload.terms 追加引用（含 id/type/fqn/displayName）"""
        updated = await self._run_upload(monkeypatch, {"found": True})
        assert len(updated) == 1
        refs = updated["tbl-hr-pg.ai_platform.hr.employees"]["terms"]
        assert refs == [
            {
                "id": "id-员工",
                "type": "glossaryTerm",
                "fullyQualifiedName": "custom-pack.员工",
                "displayName": "员工",
            }
        ]

    async def test_table_link_skips_already_linked(self, registry_codes, monkeypatch):
        """表已含同 id 术语引用 → 不重复 append（双挂并存：既有引用保留）"""
        existing_ref = {"id": "id-员工", "type": "glossaryTerm", "fullyQualifiedName": "custom-pack.员工"}
        domain_ref = {"id": "id-domain", "type": "glossaryTerm", "fullyQualifiedName": "hr-domain.招聘管理"}
        updated = await self._run_upload(
            monkeypatch,
            {"found": True, "hr-pg.ai_platform.hr.employees": {"terms": [domain_ref, dict(existing_ref)]}},
        )
        refs = updated["tbl-hr-pg.ai_platform.hr.employees"]["terms"]
        assert refs == [domain_ref, existing_ref]

    async def test_table_link_missing_table_fails_loud(self, registry_codes, monkeypatch):
        """挂载目标表缺失 → EntityNotFoundError 指向 hr 资产注册，整体不落库"""
        with pytest.raises(EntityNotFoundError, match="provision_hr_assets"):
            await self._run_upload(monkeypatch, {"found": False})
