"""provision_gateway 单元测试（批 A2）

对齐 hr/mi 现用面：spec_key 解析（未知 404）、TenantContext 压栈与恢复、
OM camelCase dict 契约、通用实体五原语 + 六域服务原语逐一对齐直调形态。
"""

from decimal import Decimal

import metadata_ingestion.entities  # noqa: F401  mi 实体注册（databaseService 等经注册表解析）

import pytest
from framework.tenant.context import TenantContext

from ontology.common.exceptions import (
    EntitySpecNotFoundError,
    EntityValidationError,
    OntologyWorkspaceUnavailableError,
)
from ontology.services.gateway.provision_gateway import provision_gateway

TENANT = "tenant-a"


class StubEntity:
    def __init__(self):
        self.id = "e1"
        self.name = "t1"
        self.fully_qualified_name = "svc.db.t1"
        self.version = Decimal("0.1")
        self.deleted = False
        self.payload = {"displayName": "表一"}


class StubUnit:
    def __init__(self):
        self.id = "u1"
        self.name = "人"
        self.display_name = "人数"
        self.payload = {}


class FakeRepo:
    """替身仓储：捕获构造 spec 与调用时租户上下文"""

    last_spec = None
    seen_tenant_ids: list = []

    def __init__(self, spec):
        self.spec = spec
        FakeRepo.last_spec = spec

    def _record(self):
        FakeRepo.seen_tenant_ids.append(TenantContext.get_tenant_id())

    async def get_by_fqn(self, session, fqn):
        self._record()
        return StubEntity()

    async def get_by_fqns(self, session, fqns, *, include_deleted=False):
        self._record()
        return [StubEntity()]

    async def get_by_id(self, session, entity_id, *, include_deleted=False):
        self._record()
        if include_deleted:
            return StubEntity()
        return None

    async def create(self, session, *, name, payload):
        self._record()
        return StubEntity()

    async def patch_entity(self, session, entity_id, operations):
        self._record()
        return StubEntity()

    async def update_entity(self, session, entity_id, *, payload=None):
        self._record()
        return StubEntity()


@pytest.fixture
def fake_repo(monkeypatch):
    from ontology.services.entity import entity_repository as repo_module

    FakeRepo.last_spec = None
    FakeRepo.seen_tenant_ids = []
    monkeypatch.setattr(repo_module, "EntityRepository", FakeRepo)
    return FakeRepo


class StubSession:
    pass


@pytest.mark.unit
@pytest.mark.asyncio
class TestSpecKeyResolution:
    async def test_unknown_spec_key_raises(self):
        with pytest.raises(EntitySpecNotFoundError):
            await provision_gateway.entity_get_by_fqn(
                StubSession(), tenant_id=TENANT, spec_key="noSuchType", fqn="x"
            )

    async def test_known_spec_keys_resolve(self, fake_repo):
        """hr/mi 消费的注册表键均可解析（资产/服务/管线/采集面）"""
        await provision_gateway.entity_get_by_fqn(
            StubSession(), tenant_id=TENANT, spec_key="table", fqn="x"
        )
        assert fake_repo.last_spec.entity_type == "table"
        await provision_gateway.entity_get_by_fqn(
            StubSession(), tenant_id=TENANT, spec_key="databaseService", fqn="x"
        )
        assert fake_repo.last_spec.entity_type == "databaseService"
        await provision_gateway.entity_get_by_fqn(
            StubSession(), tenant_id=TENANT, spec_key="ingestionPipeline", fqn="x"
        )
        assert fake_repo.last_spec.entity_type == "ingestionPipeline"
        await provision_gateway.entity_get_by_fqn(
            StubSession(), tenant_id=TENANT, spec_key="apiCollection", fqn="x"
        )
        assert fake_repo.last_spec.entity_type == "apiCollection"


@pytest.mark.unit
@pytest.mark.asyncio
class TestEntityPrimitives:
    async def test_get_by_fqn_returns_om_dict(self, fake_repo):
        result = await provision_gateway.entity_get_by_fqn(
            StubSession(), tenant_id=TENANT, spec_key="table", fqn="svc.db.t1"
        )
        assert result["id"] == "e1"
        assert result["name"] == "t1"
        assert result["fullyQualifiedName"] == "svc.db.t1"
        assert result["version"] == pytest.approx(0.1)
        assert result["deleted"] is False
        assert result["displayName"] == "表一"

    async def test_get_by_fqn_none_passthrough(self, monkeypatch):
        from ontology.services.entity import entity_repository as repo_module

        class NoneRepo(FakeRepo):
            async def get_by_fqn(self, session, fqn):
                return None

        monkeypatch.setattr(repo_module, "EntityRepository", NoneRepo)
        result = await provision_gateway.entity_get_by_fqn(
            StubSession(), tenant_id=TENANT, spec_key="table", fqn="x"
        )
        assert result is None

    async def test_get_by_id_include_deleted(self, fake_repo):
        result = await provision_gateway.entity_get_by_id(
            StubSession(), tenant_id=TENANT, spec_key="ingestionPipeline",
            entity_id="p1", include_deleted=True,
        )
        assert result["id"] == "e1"

    async def test_get_by_id_deleted_hidden_by_default(self, fake_repo):
        result = await provision_gateway.entity_get_by_id(
            StubSession(), tenant_id=TENANT, spec_key="ingestionPipeline",
            entity_id="p1",
        )
        assert result is None

    async def test_get_by_fqns_returns_list(self, fake_repo):
        result = await provision_gateway.entity_get_by_fqns(
            StubSession(), tenant_id=TENANT, spec_key="table", fqns=["a", "b"]
        )
        assert len(result) == 1
        assert result[0]["fullyQualifiedName"] == "svc.db.t1"

    async def test_create_patch_update_payload(self, fake_repo):
        created = await provision_gateway.entity_create(
            StubSession(), tenant_id=TENANT, spec_key="glossaryTerm",
            name="入职", payload={"displayName": "入职"},
        )
        assert created["id"] == "e1"
        patched = await provision_gateway.entity_patch(
            StubSession(), tenant_id=TENANT, spec_key="databaseService",
            entity_id="s1", ops=[{"op": "add", "path": "/connection", "value": {}}],
        )
        assert patched["fullyQualifiedName"] == "svc.db.t1"
        updated = await provision_gateway.entity_update_payload(
            StubSession(), tenant_id=TENANT, spec_key="ingestionPipeline",
            entity_id="p1", payload={"pipelineStatuses": []},
        )
        assert updated["id"] == "e1"


@pytest.mark.unit
@pytest.mark.asyncio
class TestTenantScope:
    async def test_tenant_pushed_and_restored(self, fake_repo):
        """原语执行期 TenantContext=tenant_id，finally 恢复上游原值"""
        TenantContext.set_tenant_id("upstream")
        try:
            await provision_gateway.entity_get_by_fqn(
                StubSession(), tenant_id=TENANT, spec_key="table", fqn="x"
            )
            assert fake_repo.seen_tenant_ids == [TENANT]
            assert TenantContext.get_tenant_id() == "upstream"
        finally:
            TenantContext.clear()

    async def test_tenant_cleared_when_upstream_absent(self, fake_repo):
        await provision_gateway.entity_get_by_fqn(
            StubSession(), tenant_id=TENANT, spec_key="table", fqn="x"
        )
        assert fake_repo.seen_tenant_ids == [TENANT]
        assert TenantContext.get_tenant_id() is None


@pytest.mark.unit
@pytest.mark.asyncio
class TestDomainServicePrimitives:
    async def _patch_service(self, monkeypatch, module_path, singleton,
                             method, recorder):
        import importlib

        module = importlib.import_module(module_path)
        target = module if singleton is None else getattr(module, singleton)
        monkeypatch.setattr(target, method, recorder)

    async def test_service_create(self, monkeypatch):
        seen = {}

        async def fake_create(entity_type, session, body):
            seen["args"] = (entity_type, body)
            return StubEntity()

        await self._patch_service(
            monkeypatch, "metadata_ingestion.services.service.service_service",
            "service_service", "create_service", fake_create,
        )
        result = await provision_gateway.service_create(
            StubSession(), tenant_id=TENANT, service_type="databaseService",
            body={"name": "pg", "serviceType": "database"},
        )
        assert seen["args"] == (
            "databaseService", {"name": "pg", "serviceType": "database"},
        )
        assert result["fullyQualifiedName"] == "svc.db.t1"

    async def test_asset_create(self, monkeypatch):
        seen = {}

        async def fake_create(entity_type, session, body):
            seen["args"] = (entity_type, body)
            return StubEntity()

        await self._patch_service(
            monkeypatch, "ontology.services.asset.asset_service",
            "asset_service", "create_asset", fake_create,
        )
        result = await provision_gateway.asset_create(
            StubSession(), tenant_id=TENANT, asset_type="database",
            body={"name": "hr", "parent": {"fullyQualifiedName": "pg"}},
        )
        assert seen["args"][0] == "database"
        assert result["id"] == "e1"

    async def test_domain_create_and_bulk_add_assets(self, monkeypatch):
        seen = {}

        async def fake_create_domain(session, body):
            seen["domain_body"] = body
            return StubEntity()

        async def fake_bulk_add(session, target_kind, target_fqn, assets):
            seen["bulk"] = (target_kind, target_fqn, assets)
            return {"added": ["svc.db.t1"]}

        await self._patch_service(
            monkeypatch, "ontology.services.domain.domain_service",
            "domain_service", "create_domain", fake_create_domain,
        )
        await self._patch_service(
            monkeypatch, "ontology.services.domain.domain_service",
            "domain_service", "bulk_add_assets", fake_bulk_add,
        )
        created = await provision_gateway.domain_create(
            StubSession(), tenant_id=TENANT,
            body={"name": "招聘", "domainType": "Aggregate"},
        )
        assert created["id"] == "e1"
        bulk = await provision_gateway.domain_bulk_add_assets(
            StubSession(), tenant_id=TENANT, domain_name="招聘",
            assets=[{"type": "table", "fullyQualifiedName": "svc.db.t1"}],
        )
        assert seen["bulk"] == (
            "domain", "招聘", [{"type": "table", "fullyQualifiedName": "svc.db.t1"}],
        )
        assert bulk == {"added": ["svc.db.t1"]}

    async def test_term_create(self, monkeypatch):
        seen = {}

        async def fake_create_term(session, body):
            seen["body"] = body
            return StubEntity()

        await self._patch_service(
            monkeypatch, "ontology.services.glossary.glossary_service",
            "glossary_term_service", "create_term", fake_create_term,
        )
        result = await provision_gateway.term_create(
            StubSession(), tenant_id=TENANT,
            body={"name": "入职", "glossary": "hr-domain", "description": "d"},
        )
        assert seen["body"]["glossary"] == "hr-domain"
        assert result["name"] == "t1"

    async def test_unit_get_and_create(self, monkeypatch):
        seen = {}

        async def fake_get_unit(session, name):
            seen["get"] = name
            return StubUnit()

        async def fake_create_unit(session, body):
            seen["create"] = body
            return StubUnit()

        await self._patch_service(
            monkeypatch, "ontology.services.metric.custom_unit_service",
            "custom_unit_service", "get_unit", fake_get_unit,
        )
        await self._patch_service(
            monkeypatch, "ontology.services.metric.custom_unit_service",
            "custom_unit_service", "create_unit", fake_create_unit,
        )
        got = await provision_gateway.unit_get(
            StubSession(), tenant_id=TENANT, name="人"
        )
        assert got == {
            "id": "u1", "name": "人", "displayName": "人数", "payload": {},
        }
        made = await provision_gateway.unit_create(
            StubSession(), tenant_id=TENANT,
            body={"name": "人", "displayName": "人数"},
        )
        assert made["name"] == "人"

    async def test_unit_get_none_passthrough(self, monkeypatch):
        async def fake_get_unit(session, name):
            return None

        await self._patch_service(
            monkeypatch, "ontology.services.metric.custom_unit_service",
            "custom_unit_service", "get_unit", fake_get_unit,
        )
        assert await provision_gateway.unit_get(
            StubSession(), tenant_id=TENANT, name="ghost"
        ) is None

    async def test_metric_create(self, monkeypatch):
        seen = {}

        async def fake_create_metric(session, body):
            seen["body"] = body
            return StubEntity()

        await self._patch_service(
            monkeypatch, "ontology.services.metric.metric_service",
            "metric_service", "create_metric", fake_create_metric,
        )
        result = await provision_gateway.metric_create(
            StubSession(), tenant_id=TENANT,
            body={"name": "headcount", "displayName": "编制"},
        )
        assert seen["body"]["name"] == "headcount"
        assert result["id"] == "e1"


@pytest.mark.unit
@pytest.mark.asyncio
class TestTagAndDataProductPrimitives:
    """分类挂载与数据产品三原语（hr 治理联动批 A）：透传 + 租户压栈 + 异常透传"""

    async def _patch_service(self, monkeypatch, module_path, singleton,
                             method, recorder):
        import importlib

        module = importlib.import_module(module_path)
        target = module if singleton is None else getattr(module, singleton)
        monkeypatch.setattr(target, method, recorder)

    async def test_tag_apply_passthrough(self, monkeypatch):
        seen = {}

        async def fake_apply(session, collection, entity_fqn, tag_fqn):
            seen["args"] = (collection, entity_fqn, tag_fqn)
            seen["tenant"] = TenantContext.get_tenant_id()
            return StubEntity()

        await self._patch_service(
            monkeypatch, "ontology.services.classification.tag_application_service",
            "tag_application_service", "apply_tag", fake_apply,
        )
        result = await provision_gateway.tag_apply(
            StubSession(), tenant_id=TENANT, collection="tables",
            entity_fqn="svc.db.t1", tag_fqn="HR人力资源类",
        )
        assert seen["args"] == ("tables", "svc.db.t1", "HR人力资源类")
        assert seen["tenant"] == TENANT
        assert result["fullyQualifiedName"] == "svc.db.t1"
        assert TenantContext.get_tenant_id() is None

    async def test_tag_apply_domain_error_passthrough(self, monkeypatch):
        from ontology.common.exceptions import EntityConflictError

        async def fake_apply(session, collection, entity_fqn, tag_fqn):
            raise EntityConflictError(f"标签已挂载: {tag_fqn}")

        await self._patch_service(
            monkeypatch, "ontology.services.classification.tag_application_service",
            "tag_application_service", "apply_tag", fake_apply,
        )
        with pytest.raises(EntityConflictError):
            await provision_gateway.tag_apply(
                StubSession(), tenant_id=TENANT, collection="tables",
                entity_fqn="svc.db.t1", tag_fqn="HR人力资源类",
            )

    async def test_tag_remove_passthrough(self, monkeypatch):
        seen = {}

        async def fake_remove(session, collection, entity_fqn, tag_fqn):
            seen["args"] = (collection, entity_fqn, tag_fqn)
            seen["tenant"] = TenantContext.get_tenant_id()
            return StubEntity()

        await self._patch_service(
            monkeypatch, "ontology.services.classification.tag_application_service",
            "tag_application_service", "remove_tag", fake_remove,
        )
        result = await provision_gateway.tag_remove(
            StubSession(), tenant_id=TENANT, collection="tables",
            entity_fqn="svc.db.t1", tag_fqn="HR人力资源类",
        )
        assert seen["args"] == ("tables", "svc.db.t1", "HR人力资源类")
        assert seen["tenant"] == TENANT
        assert result["id"] == "e1"

    async def test_data_product_create_passthrough(self, monkeypatch):
        seen = {}

        async def fake_create(session, body):
            seen["body"] = body
            seen["tenant"] = TenantContext.get_tenant_id()
            return StubEntity()

        await self._patch_service(
            monkeypatch, "ontology.services.domain.domain_service",
            "domain_service", "create_data_product", fake_create,
        )
        result = await provision_gateway.data_product_create(
            StubSession(), tenant_id=TENANT,
            body={"name": "hr_core_assets", "domain": "HR"},
        )
        assert seen["body"]["domain"] == "HR"
        assert seen["tenant"] == TENANT
        assert result["name"] == "t1"


class _FakeApplicationService:
    def __init__(self, existing: dict | None, raise_not_found: bool = False):
        self._existing = existing
        self._raise_not_found = raise_not_found
        self.created_with = None

    async def get_application(self, session, name):
        if self._raise_not_found:
            from ontology.common.exceptions import EntityNotFoundError

            raise EntityNotFoundError(f"本体应用不存在: {name}")
        return self._existing

    async def create_application(self, session, data, user_id):
        self.created_with = (data, user_id)
        return {"name": data["name"], "created": True}


class _FakeWorkspaceService:
    """工作区服务替身：记录调用时的租户/应用上下文"""

    def __init__(self, existing_classes=(), existing_properties=(),
                 existing_mappings=(), existing_rules=()):
        self._classes = list(existing_classes)
        self._properties = list(existing_properties)
        self._mappings = list(existing_mappings)
        self._rules = list(existing_rules)
        self.created_classes = []
        self.created_properties = []
        self.created_mappings = []
        self.created_rules = []
        self.generated_bodies = []
        self.contexts = []

    def _context(self):
        from ontology.services.workspace.graph_naming import CURRENT_APPLICATION

        self.contexts.append(
            (TenantContext.get_tenant_id(), CURRENT_APPLICATION.get())
        )

    async def list_classes(self, search=None):
        from ontology.services.workspace.model_service import RESOURCE_BASE

        return [{"name": n, "uri": RESOURCE_BASE + n} for n in self._classes]

    async def list_properties(self, search=None):
        from ontology.services.workspace.model_service import RESOURCE_BASE

        return [{"name": n, "uri": RESOURCE_BASE + n} for n in self._properties]

    async def create_class(self, data, session=None):
        self._context()
        self.created_classes.append(data)
        return {"name": data["name"], "id": "c-new"}

    async def create_property(self, data, session=None):
        self._context()
        self.created_properties.append(data)
        return {"name": data["name"], "id": "p-new"}

    async def list_mappings(self, search=None, limit=200):
        return self._mappings

    async def create_mapping(self, data):
        self._context()
        self.created_mappings.append(data)
        return {"id": "m1"}

    async def list_rules(self, search=None, limit=100):
        return [{"name": n} for n in self._rules]

    async def create_rule(self, data):
        self._context()
        self.created_rules.append(data)
        return {"name": data["name"], "id": "r1"}

    async def generate_individuals(self, data):
        self._context()
        self.generated_bodies.append(data)
        return {"created": 1, "skipped": 0, "errors": [], "total": 1}


class TestApplicationEnsurePrimitives:
    async def test_application_ensure_creates(self, monkeypatch):
        import ontology.services.workspace.application_service as app_module

        fake = _FakeApplicationService(existing=None, raise_not_found=True)
        monkeypatch.setattr(app_module, "ontology_application_service", fake)
        result = await provision_gateway.application_ensure(
            StubSession(), tenant_id=TENANT,
            body={"name": "hr_system", "displayName": "HR 业务本体"},
        )
        assert fake.created_with[1] is None
        assert result == {"name": "hr_system", "created": True}

    async def test_application_ensure_existing_passthrough(self, monkeypatch):
        import ontology.services.workspace.application_service as app_module

        fake = _FakeApplicationService(existing={"name": "hr_system", "id": "a1"})
        monkeypatch.setattr(app_module, "ontology_application_service", fake)
        result = await provision_gateway.application_ensure(
            StubSession(), tenant_id=TENANT, body={"name": "hr_system"}
        )
        assert fake.created_with is None
        assert result == {"name": "hr_system", "id": "a1"}

    async def test_application_ensure_name_required(self):
        with pytest.raises(EntityValidationError):
            await provision_gateway.application_ensure(
                StubSession(), tenant_id=TENANT, body={"name": "  "}
            )


class TestWorkspacePrimitives:
    async def test_model_ensure_creates_and_skips(self, monkeypatch):
        import ontology.services.workspace.model_service as model_module

        fake = _FakeWorkspaceService(
            existing_classes=["Employee"], existing_properties=["employeeNo"],
        )
        monkeypatch.setattr(model_module, "ontology_model_service", fake)
        result = await provision_gateway.model_ensure(
            StubSession(), tenant_id=TENANT,
            body={
                "application": "hr_system",
                "classes": [{"name": "Employee", "label": "员工"},
                            {"name": "Position", "label": "岗位"}],
                "properties": [{"name": "employeeNo", "label": "工号",
                                "propertyType": "DATATYPE"}],
            },
        )
        from ontology.services.workspace.model_service import RESOURCE_BASE

        assert result["classesCreated"] == 1
        assert result["classesSkipped"] == 1
        assert result["propertiesCreated"] == 0
        assert result["propertiesSkipped"] == 1
        assert result["classUris"] == {
            "Employee": RESOURCE_BASE + "Employee",
            "Position": RESOURCE_BASE + "c-new",
        }
        assert result["propertyUris"] == {
            "employeeNo": RESOURCE_BASE + "employeeNo",
        }
        assert fake.contexts == [(TENANT, "hr_system")]

    async def test_model_ensure_application_required(self):
        with pytest.raises(EntityValidationError):
            await provision_gateway.model_ensure(
                StubSession(), tenant_id=TENANT, body={"classes": []}
            )

    async def test_mapping_ensure_dedup_by_pair(self, monkeypatch):
        import ontology.services.workspace.mapping_service as mapping_module
        from ontology.services.workspace.model_service import to_reference

        fake = _FakeWorkspaceService(
            existing_mappings=[
                {"sourceField": "hr.employees.employee_no",
                 "targetProperty": to_reference("Employee.employeeNo")},
            ],
        )
        monkeypatch.setattr(mapping_module, "ontology_mapping_service", fake)
        result = await provision_gateway.mapping_ensure(
            StubSession(), tenant_id=TENANT,
            body={
                "application": "hr_system",
                "mappings": [
                    {"sourceField": "hr.employees.employee_no",
                     "targetProperty": "Employee.employeeNo"},
                    {"sourceField": "hr.positions.title",
                     "targetProperty": "Position.title"},
                ],
            },
        )
        assert result == {"created": 1, "skipped": 1, "total": 2}
        assert len(fake.created_mappings) == 1

    async def test_individual_generate_passthrough(self, monkeypatch):
        import ontology.services.workspace.individual_service as individual_module

        fake = _FakeWorkspaceService()
        monkeypatch.setattr(individual_module, "ontology_individual_service", fake)
        body = {
            "application": "hr_system", "class": "Employee",
            "rows": [{"employee_no": "E001"}], "businessKeyField": "employee_no",
        }
        result = await provision_gateway.individual_generate(
            StubSession(), tenant_id=TENANT, body=body
        )
        assert fake.generated_bodies == [body]
        assert result["created"] == 1
        assert fake.contexts == [(TENANT, "hr_system")]

    async def test_rule_ensure_dedup_by_name(self, monkeypatch):
        import ontology.services.workspace.rule_service as rule_module

        fake = _FakeWorkspaceService(existing_rules=["ActiveEmployee"])
        monkeypatch.setattr(rule_module, "ontology_rule_service", fake)
        rules = [
            {"name": "ActiveEmployee", "content": "CONSTRUCT {} WHERE {}"},
            {"name": "HighPerformer", "content": "CONSTRUCT {} WHERE {}"},
        ]
        result = await provision_gateway.rule_ensure(
            StubSession(), tenant_id=TENANT,
            body={"application": "hr_system", "rules": rules},
        )
        assert result == {"created": 1, "skipped": 1, "total": 2}
        assert [r["name"] for r in fake.created_rules] == ["HighPerformer"]

    async def test_workspace_unavailable_translated(self, monkeypatch):
        import httpx

        import ontology.services.workspace.model_service as model_module

        class _DownService:
            async def list_classes(self, search=None):
                raise httpx.ConnectError("connection refused")

        monkeypatch.setattr(model_module, "ontology_model_service", _DownService())
        with pytest.raises(OntologyWorkspaceUnavailableError):
            await provision_gateway.model_ensure(
                StubSession(), tenant_id=TENANT,
                body={"application": "hr_system", "classes": []},
            )

    async def test_application_context_reset_after_call(self, monkeypatch):
        import ontology.services.workspace.model_service as model_module
        from ontology.services.workspace.graph_naming import CURRENT_APPLICATION

        fake = _FakeWorkspaceService()
        monkeypatch.setattr(model_module, "ontology_model_service", fake)
        await provision_gateway.model_ensure(
            StubSession(), tenant_id=TENANT,
            body={"application": "hr_system", "classes": [{"name": "X", "label": "X"}]},
        )
        assert CURRENT_APPLICATION.get() == "default"
