"""映射治理服务与写入面记修订单测（本体中心详情与映射治理增强 批 A）

review_mapping 状态流转各分支（采纳/驳回缺意见/版本冲突/非法 decision）、
修订写入（内部短会话尽力而为：失败吞错告警）与倒序查询、创建/更新/删除
走同一服务方法自动记修订（inner 面无操作人记 system）、详情聚合与来源字
段缺失提示、发布详情行投影补审核字段。Fuseki/会话走注入替身，不真连。
"""

from types import SimpleNamespace

import pytest

import ontology.services.workspace.mapping_governance_service as governance_module
import ontology.services.workspace.mapping_service as mapping_module
import ontology.services.workspace.model_service as model_module
from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityValidationError,
)
from ontology.services.workspace.mapping_service import OntologyMappingService
from ontology.services.workspace.model_service import RESOURCE_BASE
from ontology.services.workspace.release_service import _release_row_item

GRAPH = "http://kcloudy/ontology/tenant-a/default"
PROP_URI = RESOURCE_BASE + "p1"
MAP_ID = "11111111-1111-4111-8111-111111111111"

PROPERTIES = [
    {
        "id": "p1",
        "uri": PROP_URI,
        "name": "total_amount",
        "label": "总金额",
        "domain": ["订单域"],
        "range": ["xsd:decimal"],
    }
]


class StubFuseki:
    def __init__(self, mapping_rows=None):
        self.updates: list[str] = []
        self._mapping_rows = mapping_rows if mapping_rows is not None else []

    async def query(self, sparql: str):
        return {"results": {"bindings": list(self._mapping_rows)}}

    async def update(self, sparql: str):
        self.updates.append(sparql)


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


def _mapping_row(status="REVIEW", version=2):
    return {
        "res": _uri(RESOURCE_BASE + MAP_ID),
        "id": _lit(MAP_ID),
        "field": _lit("pg.shop.orders.total"),
        "property": _uri(PROP_URI),
        "status": _lit(status),
        "version": _lit(str(version)),
        "updatedAt": _lit("2026-12-08T00:00:00+00:00"),
    }


@pytest.fixture
def tenant(monkeypatch):
    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.fixture
def property_pool(monkeypatch):
    async def fake_list_properties():
        return PROPERTIES

    monkeypatch.setattr(model_module.ontology_model_service, "list_properties", fake_list_properties)


@pytest.fixture
def revision_capture(monkeypatch):
    """拦截修订写入：返回捕获列表（不触库）"""
    captured: list[dict] = []

    async def fake_record(**kwargs):
        captured.append(kwargs)

    monkeypatch.setattr(governance_module, "record_mapping_revision", fake_record)
    return captured


async def _fake_list_revisions_empty(session, mapping_id, limit=20):
    return []


def _service(rows=None) -> OntologyMappingService:
    return OntologyMappingService(StubFuseki(rows))


@pytest.mark.unit
@pytest.mark.asyncio
class TestReviewMapping:
    async def test_accept_writes_predicates_version_bump_and_revision(
        self, tenant, revision_capture
    ):
        service = _service([_mapping_row(status="REVIEW", version=2)])
        await service.review_mapping(
            MAP_ID, "ACCEPTED", None, 2, operator_id="u1"
        )
        update = "\n".join(service._fuseki().updates)
        assert 'om:status "ACCEPTED"' in update
        assert 'om:reviewedBy "u1"' in update
        assert "om:version 3" in update
        assert revision_capture[0]["action"] == "review"
        assert revision_capture[0]["version"] == 3
        assert revision_capture[0]["operator_id"] == "u1"

    async def test_rejected_without_comment_rejected(self, tenant, revision_capture):
        service = _service([_mapping_row()])
        with pytest.raises(EntityValidationError, match="驳回必须填写审核意见"):
            await service.review_mapping(MAP_ID, "REJECTED", None, 2, operator_id="u1")
        assert revision_capture == []

    async def test_version_conflict_maps_conflict(self, tenant, revision_capture):
        service = _service([_mapping_row(version=2)])
        with pytest.raises(EntityConflictError, match="版本冲突"):
            await service.review_mapping(MAP_ID, "ACCEPTED", None, 1, operator_id="u1")
        assert revision_capture == []

    async def test_invalid_decision_rejected(self, tenant, revision_capture):
        service = _service([_mapping_row()])
        with pytest.raises(EntityValidationError, match="ACCEPTED/REJECTED"):
            await service.review_mapping(MAP_ID, "APPROVED", None, 2, operator_id="u1")

    async def test_rejected_comment_recorded(self, tenant, revision_capture):
        service = _service([_mapping_row()])
        await service.review_mapping(
            MAP_ID, "REJECTED", "目标属性口径不符", 2, operator_id="u1"
        )
        update = "\n".join(service._fuseki().updates)
        assert 'om:status "REJECTED"' in update
        assert "目标属性口径不符" in update
        assert revision_capture[0]["comment"] == "目标属性口径不符"


@pytest.mark.unit
@pytest.mark.asyncio
class TestMutationRevisions:
    async def test_create_records_revision_with_operator(self, tenant, property_pool, revision_capture, monkeypatch):
        service = _service([])

        async def fake_get(mapping_id):
            return {"id": mapping_id, "version": 1}

        monkeypatch.setattr(service, "get_mapping", fake_get)
        await service.create_mapping(
            {"sourceField": "pg.a.b.c", "targetProperty": "p1", "status": "DRAFT"},
            "u2",
        )
        assert revision_capture[0]["action"] == "create"
        assert revision_capture[0]["operator_id"] == "u2"
        assert revision_capture[0]["version"] == 1

    async def test_inner_face_without_operator_records_system(self, tenant, property_pool, revision_capture, monkeypatch):
        service = _service([])

        async def fake_get(mapping_id):
            return {"id": mapping_id, "version": 1}

        monkeypatch.setattr(service, "get_mapping", fake_get)
        await service.create_mapping({"sourceField": "pg.a.b.c", "targetProperty": "p1"})
        # inner 面无操作人透传 None，"system" 兜底在 record_mapping_revision 内
        # （TestRecordRevision::test_writes_row_with_defaults 钉死）
        assert revision_capture[0]["operator_id"] is None

    async def test_update_carries_created_predicates_and_records(self, tenant, property_pool, revision_capture):
        row = _mapping_row(status="DRAFT", version=1)
        row["createdBy"] = _lit("creator-1")
        row["createdAt"] = _lit("2026-12-01T00:00:00+00:00")
        service = _service([row])
        await service.update_mapping(
            MAP_ID,
            {"sourceField": "pg.a.b.c", "targetProperty": "p1", "expectedVersion": 1},
            "u3",
        )
        update = "\n".join(service._fuseki().updates)
        assert 'om:createdBy "creator-1"' in update
        assert revision_capture[0]["action"] == "update"
        assert revision_capture[0]["version"] == 2

    async def test_delete_records_before_removal(self, tenant, revision_capture):
        removed: list[str] = []

        async def fake_remove(uri):
            removed.append(uri)

        service = _service([_mapping_row()])
        monkey_remove = pytest.MonkeyPatch()
        monkey_remove.setattr(service, "_remove_subject", fake_remove)
        try:
            await service.delete_mapping(MAP_ID, "u4")
        finally:
            monkey_remove.undo()
        # 先记修订（快照为删除前内容）再删主语
        assert revision_capture[0]["action"] == "delete"
        assert revision_capture[0]["snapshot"]["id"] == MAP_ID
        assert removed == [RESOURCE_BASE + MAP_ID]


class StubRevisionSession:
    def __init__(self, fail_commit=False):
        self.added = []
        self.committed = 0
        self._fail_commit = fail_commit

    async def execute(self, *_args, **_kwargs):
        return SimpleNamespace(scalar=lambda: None)

    def add(self, row):
        self.added.append(row)

    async def commit(self):
        if self._fail_commit:
            raise RuntimeError("db down")
        self.committed += 1

    async def close(self):
        pass


@pytest.mark.unit
@pytest.mark.asyncio
class TestRecordRevision:
    async def test_writes_row_with_defaults(self, tenant, monkeypatch):
        sessions: list[StubRevisionSession] = []

        def fake_create_session():
            session = StubRevisionSession()
            sessions.append(session)
            return session

        monkeypatch.setattr(
            "framework.database.core.engine.create_session", fake_create_session
        )
        await governance_module.record_mapping_revision(
            mapping_id=MAP_ID,
            action="create",
            version=1,
            snapshot={"id": MAP_ID},
        )
        row = sessions[0].added[0]
        assert row.revision_no == 1
        assert row.operator_id == "system"
        assert row.application_id == "default"
        assert sessions[0].committed == 1

    async def test_failure_is_swallowed_with_warning(self, tenant, monkeypatch):
        def fake_create_session():
            return StubRevisionSession(fail_commit=True)

        monkeypatch.setattr(
            "framework.database.core.engine.create_session", fake_create_session
        )
        # 尽力而为：不抛异常
        await governance_module.record_mapping_revision(
            mapping_id=MAP_ID, action="update", version=2, snapshot={"id": MAP_ID}
        )

    async def test_unique_constraint_race_is_swallowed(self, tenant, monkeypatch):
        """并发修订撞唯一约束（revision_no 撞号）：吞错不抛、主操作不受影响"""

        class RaceSession(StubRevisionSession):
            async def commit(self):
                from sqlalchemy.exc import IntegrityError

                raise IntegrityError(
                    "duplicate key", params=None, orig=Exception("uq_om_mapping_revision_no")
                )

        def fake_create_session():
            return RaceSession()

        monkeypatch.setattr(
            "framework.database.core.engine.create_session", fake_create_session
        )
        await governance_module.record_mapping_revision(
            mapping_id=MAP_ID, action="update", version=2, snapshot={"id": MAP_ID}
        )


@pytest.mark.unit
@pytest.mark.asyncio
class TestDetailAggregation:
    async def test_missing_table_reports_source_field_missing(self, tenant, property_pool, monkeypatch):
        async def fake_get_mapping(mapping_id):
            return {
                "id": MAP_ID,
                "sourceField": "pg.shop.orders.total",
                "sourceType": "COLUMN",
                "targetProperty": PROP_URI,
                "status": "DRAFT",
                "version": 1,
            }

        monkeypatch.setattr(
            mapping_module.ontology_mapping_service, "get_mapping", fake_get_mapping
        )
        monkeypatch.setattr(
            governance_module, "list_revisions", _fake_list_revisions_empty
        )

        class StubRepo:
            def __init__(self, spec):
                pass

            async def get_by_fqn(self, session, fqn):
                return None

        from ontology.services.entity import entity_repository as repo_module

        monkeypatch.setattr(repo_module, "EntityRepository", StubRepo)
        detail = await governance_module.get_mapping_detail(object(), MAP_ID)
        assert detail["sourceFieldCheck"]["sourceFieldMissing"] is True
        assert "pg.shop.orders" in detail["sourceFieldCheck"]["hint"]
        assert detail["sourceFieldCheck"]["kind"] == "COLUMN"
        assert detail["targetPropertyInfo"]["label"] == "总金额"

    async def test_existing_table_and_column_passes(self, tenant, property_pool, monkeypatch):
        async def fake_get_mapping(mapping_id):
            return {
                "id": MAP_ID,
                "sourceField": "pg.shop.orders.total",
                "sourceType": None,
                "targetProperty": PROP_URI,
                "status": "DRAFT",
                "version": 1,
            }

        monkeypatch.setattr(
            mapping_module.ontology_mapping_service, "get_mapping", fake_get_mapping
        )
        monkeypatch.setattr(
            governance_module, "list_revisions", _fake_list_revisions_empty
        )

        class StubEntity:
            fully_qualified_name = "pg.shop.orders"
            name = "orders"
            payload = {"columns": [{"name": "total"}, {"name": "id"}]}

        class StubRepo:
            def __init__(self, spec):
                pass

            async def get_by_fqn(self, session, fqn):
                return StubEntity()

        from ontology.services.entity import entity_repository as repo_module

        monkeypatch.setattr(repo_module, "EntityRepository", StubRepo)
        detail = await governance_module.get_mapping_detail(object(), MAP_ID)
        assert detail["sourceFieldCheck"]["sourceFieldMissing"] is False
        assert detail["sourceFieldCheck"]["column"] == "total"

    async def test_metric_source_missing_reports_hint(self, tenant, property_pool, monkeypatch):
        async def fake_get_mapping(mapping_id):
            return {
                "id": MAP_ID,
                "sourceField": "gm_monthly_amount",
                "sourceType": "METRIC",
                "targetProperty": PROP_URI,
                "status": "DRAFT",
                "version": 1,
            }

        monkeypatch.setattr(
            mapping_module.ontology_mapping_service, "get_mapping", fake_get_mapping
        )
        monkeypatch.setattr(
            governance_module, "list_revisions", _fake_list_revisions_empty
        )

        class StubRepo:
            def __init__(self, spec):
                pass

            async def get_by_fqn(self, session, fqn):
                return None

        from ontology.services.entity import entity_repository as repo_module

        monkeypatch.setattr(repo_module, "EntityRepository", StubRepo)
        detail = await governance_module.get_mapping_detail(object(), MAP_ID)
        assert detail["sourceFieldCheck"]["kind"] == "METRIC"
        assert detail["sourceFieldCheck"]["sourceFieldMissing"] is True
        assert "gm_monthly_amount" in detail["sourceFieldCheck"]["hint"]

    async def test_metric_source_existing_passes(self, tenant, property_pool, monkeypatch):
        async def fake_get_mapping(mapping_id):
            return {
                "id": MAP_ID,
                "sourceField": "gm_monthly_amount",
                "sourceType": "METRIC",
                "targetProperty": PROP_URI,
                "status": "DRAFT",
                "version": 1,
            }

        monkeypatch.setattr(
            mapping_module.ontology_mapping_service, "get_mapping", fake_get_mapping
        )
        monkeypatch.setattr(
            governance_module, "list_revisions", _fake_list_revisions_empty
        )

        class StubMetric:
            fully_qualified_name = "gm_monthly_amount"
            name = "monthly_amount"

        class StubRepo:
            def __init__(self, spec):
                pass

            async def get_by_fqn(self, session, fqn):
                return StubMetric()

        from ontology.services.entity import entity_repository as repo_module

        monkeypatch.setattr(repo_module, "EntityRepository", StubRepo)
        detail = await governance_module.get_mapping_detail(object(), MAP_ID)
        assert detail["sourceFieldCheck"]["sourceFieldMissing"] is False
        assert detail["sourceFieldCheck"]["metric"]["name"] == "monthly_amount"

    async def test_column_missing_reports_hint(self, tenant, property_pool, monkeypatch):
        async def fake_get_mapping(mapping_id):
            return {
                "id": MAP_ID,
                "sourceField": "pg.shop.orders.not_there",
                "sourceType": None,
                "targetProperty": PROP_URI,
                "status": "DRAFT",
                "version": 1,
            }

        monkeypatch.setattr(
            mapping_module.ontology_mapping_service, "get_mapping", fake_get_mapping
        )
        monkeypatch.setattr(
            governance_module, "list_revisions", _fake_list_revisions_empty
        )

        class StubEntity:
            fully_qualified_name = "pg.shop.orders"
            name = "orders"
            payload = {"columns": [{"name": "total"}]}

        class StubRepo:
            def __init__(self, spec):
                pass

            async def get_by_fqn(self, session, fqn):
                return StubEntity()

        from ontology.services.entity import entity_repository as repo_module

        monkeypatch.setattr(repo_module, "EntityRepository", StubRepo)
        detail = await governance_module.get_mapping_detail(object(), MAP_ID)
        assert detail["sourceFieldCheck"]["sourceFieldMissing"] is True
        assert "not_there" in detail["sourceFieldCheck"]["hint"]


async def _fake_list_revisions(session, mapping_id, limit=20):
    return []


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleaseRowItem:
    def test_reviewer_fields_projected_when_present(self):
        row = {
            "id": _lit("r1"),
            "version": _lit("v3"),
            "status": _lit("APPROVED"),
            "createdAt": _lit("2026-12-01T00:00:00+00:00"),
            "reviewer": _lit("u1"),
            "reviewedAt": _lit("2026-12-02T00:00:00+00:00"),
        }
        item = _release_row_item(row)
        assert item["reviewer"] == "u1"
        assert item["reviewedAt"] == "2026-12-02T00:00:00+00:00"

    def test_reviewer_fields_default_none_when_absent(self):
        row = {"id": _lit("r1"), "version": _lit("v3"), "createdAt": _lit("t")}
        item = _release_row_item(row)
        assert item["reviewer"] is None
        assert item["reviewedAt"] is None
