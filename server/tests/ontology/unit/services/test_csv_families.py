"""C1 csv 扩面家族导出导入单元测试

- glossaryTerm：术语子树导出（复用 glossary 树列）+ 导入按 FQN 幂等 upsert
- classification：分类+子标签树导出/导入
- 服务族：扁平导出经响应脱敏变换器（连接凭证不明文出现）
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import (
    CLASSIFICATION_SPEC,
    GLOSSARY_SPEC,
    GLOSSARY_TERM_SPEC,
    METRIC_SPEC,
    TAG_SPEC,
)
from metadata_ingestion.entities import SERVICE_SPECS
from ontology.models.classification import ClassificationEntity, TagEntity
from ontology.models.glossary import GlossaryTermEntity
from metadata_ingestion.models.service import ServiceEntity
from ontology.services.entity import csv_service as csv_module
from ontology.services.entity.csv_service import CsvImportError, entity_csv_service


def _index(monkeypatch) -> dict[str, object]:
    index: dict[str, object] = {}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_update_entity(self, session, entity_id, **kwargs):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id:
                if "payload" in kwargs:
                    entity.payload = kwargs["payload"]
                return entity
        raise EntityNotFoundError(f"未登记实体: {entity_id}")

    monkeypatch.setattr(csv_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(csv_module.EntityRepository, "update_entity", fake_update_entity)
    return index


def _session(index: dict | None = None):
    session = AsyncMock()
    session.add = MagicMock()
    if index is not None:
        def _register(entity):
            fqn = getattr(entity, "fully_qualified_name", None)
            if fqn:
                index[fqn] = entity

        session.add.side_effect = _register
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    result.scalars.return_value.all.return_value = []
    session.execute.return_value = result
    return session


def _term(fqn: str, status="Draft", **payload_extra) -> GlossaryTermEntity:
    segments = fqn.split(".")
    payload = {"displayName": fqn, "description": "", "status": status, **payload_extra}
    if len(segments) > 2:
        payload["parent"] = {"fullyQualifiedName": ".".join(segments[:-1])}
    entity = GlossaryTermEntity(
        name=segments[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = f"term-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _classification(fqn: str, **payload_extra) -> ClassificationEntity:
    entity = ClassificationEntity(
        name=fqn,
        fully_qualified_name=fqn,
        tenant_id="t1",
        payload={"displayName": fqn, "description": "", **payload_extra},
    )
    entity.id = f"cls-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _tag(fqn: str) -> TagEntity:
    segments = fqn.split(".")
    payload = {"displayName": fqn, "description": ""}
    if len(segments) > 2:
        payload["parent"] = {"fullyQualifiedName": ".".join(segments[:-1])}
    entity = TagEntity(
        name=segments[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = f"tag-{fqn}"
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestTermTreeCsv:
    async def test_export_term_subtree_contains_root_and_descendants(self, monkeypatch):
        index = _index(monkeypatch)
        index["crm.customer"] = _term("crm.customer")
        index["crm.customer.vip"] = _term("crm.customer.vip")
        root = index["crm.customer"]

        async def fake_iter(session, prefix_fqn):
            return [index["crm.customer.vip"]]

        monkeypatch.setattr(entity_csv_service, "_iter_glossary_terms", fake_iter)
        csv_text = await entity_csv_service.export(_session(), GLOSSARY_TERM_SPEC, "crm.customer")
        lines = csv_text.strip().splitlines()
        assert lines[0] == "name,parent,displayName,description,status"
        assert lines[1].startswith("customer,,")
        assert lines[2].startswith("vip,crm.customer,")

    async def test_export_missing_root_raises(self, monkeypatch):
        _index(monkeypatch)
        with pytest.raises(EntityNotFoundError):
            await entity_csv_service.export(_session(), GLOSSARY_TERM_SPEC, "ghost.root")

    async def test_import_upserts_existing_and_creates_missing(self, monkeypatch):
        index = _index(monkeypatch)
        index["crm"] = _term("crm")
        index["crm.customer"] = _term("crm.customer")
        csv_text = "\n".join(
            [
                "name,parent,displayName,description,status",
                "vip,crm.customer,VIP,重要客户,Approved",
            ]
        )
        session = _session(index)
        report = await entity_csv_service.import_csv(
            session, GLOSSARY_TERM_SPEC, "crm.customer", csv_text
        )
        assert report["created"] == 1
        assert report["updated"] == 0

    async def test_import_updates_existing_by_fqn(self, monkeypatch):
        index = _index(monkeypatch)
        index["crm"] = _term("crm")
        index["crm.customer"] = _term("crm.customer")
        index["crm.customer.vip"] = _term("crm.customer.vip")
        csv_text = "\n".join(
            [
                "name,parent,displayName,description,status",
                "vip,crm.customer,VIP2,已更新,Approved",
            ]
        )
        session = _session(index)
        report = await entity_csv_service.import_csv(
            session, GLOSSARY_TERM_SPEC, "crm.customer", csv_text
        )
        assert report["updated"] == 1
        assert index["crm.customer.vip"].payload["displayName"] == "VIP2"

    async def test_import_dry_run_creates_nothing(self, monkeypatch):
        index = _index(monkeypatch)
        index["crm"] = _term("crm")
        index["crm.customer"] = _term("crm.customer")
        csv_text = "name,parent,displayName,description,status\nvip,crm.customer,,,"
        session = _session(index)
        report = await entity_csv_service.import_csv(
            session, GLOSSARY_TERM_SPEC, "crm.customer", csv_text, dry_run=True
        )
        assert report["dryRun"] is True
        assert report["created"] == 1
        session.add.assert_not_called()

    async def test_import_parent_outside_root_reports_row(self, monkeypatch):
        index = _index(monkeypatch)
        index["crm"] = _term("crm")
        index["crm.customer"] = _term("crm.customer")
        csv_text = "name,parent,displayName,description,status\nx,crm.other,,,"
        with pytest.raises(CsvImportError) as exc_info:
            await entity_csv_service.import_csv(
                _session(index), GLOSSARY_TERM_SPEC, "crm.customer", csv_text
            )
        assert exc_info.value.errors[0]["row"] == 2


@pytest.mark.unit
class TestClassificationTreeCsv:
    async def test_export_contains_classification_and_tag_rows(self, monkeypatch):
        index = _index(monkeypatch)
        index["PII"] = _classification("PII", mutuallyExclusive=True)

        async def fake_descendants(session, spec, root_fqn):
            assert spec is TAG_SPEC
            return [_tag("PII.Email"), _tag("PII.Email.Work")]

        monkeypatch.setattr(entity_csv_service, "_iter_descendants", fake_descendants)
        csv_text = await entity_csv_service.export(_session(), CLASSIFICATION_SPEC, "PII")
        lines = csv_text.strip().splitlines()
        assert lines[0] == "name,parent,displayName,description,mutuallyExclusive"
        assert lines[1] == "PII,,PII,,True"
        assert lines[2] == "Email,PII,PII.Email,,"
        assert lines[3] == "Work,PII.Email,PII.Email.Work,,"

    async def test_import_creates_missing_tags_and_updates_existing(self, monkeypatch):
        index = _index(monkeypatch)
        index["PII"] = _classification("PII", mutuallyExclusive=True)
        index["PII.Email"] = _tag("PII.Email")
        csv_text = "\n".join(
            [
                "name,parent,displayName,description,mutuallyExclusive",
                "Email,PII,邮箱地址,,",
                "Phone,PII,电话,,",
            ]
        )
        session = _session(index)
        report = await entity_csv_service.import_csv(
            session, CLASSIFICATION_SPEC, "PII", csv_text
        )
        assert report["created"] == 1
        assert report["updated"] == 1
        assert index["PII.Email"].payload["displayName"] == "邮箱地址"

    async def test_import_dry_run_writes_nothing(self, monkeypatch):
        index = _index(monkeypatch)
        index["PII"] = _classification("PII")
        csv_text = "name,parent,displayName,description,mutuallyExclusive\nEmail,PII,,,"
        session = _session(index)
        report = await entity_csv_service.import_csv(
            session, CLASSIFICATION_SPEC, "PII", csv_text, dry_run=True
        )
        assert report["dryRun"] is True
        session.add.assert_not_called()

    async def test_import_unknown_parent_reports_row(self, monkeypatch):
        index = _index(monkeypatch)
        index["PII"] = _classification("PII")
        csv_text = "name,parent,displayName,description,mutuallyExclusive\nx,PII.Ghost,,,"
        with pytest.raises(CsvImportError):
            await entity_csv_service.import_csv(
                _session(index), CLASSIFICATION_SPEC, "PII", csv_text
            )


@pytest.mark.unit
class TestServiceFlatCsvMasking:
    async def test_export_masks_connection_credentials(self, monkeypatch):
        index = _index(monkeypatch)
        spec = SERVICE_SPECS["databaseService"]
        entity = ServiceEntity(
            name="pg.prod",
            fully_qualified_name="pg.prod",
            tenant_id="t1",
            payload={
                "displayName": "生产库",
                "description": "",
                "serviceType": "Postgres",
                "connection": {
                    "config": {"username": "alice", "password": "sup3r-secret"}
                },
            },
        )
        entity.id = "svc-1"
        entity.version = Decimal("0.1")
        index["pg.prod"] = entity

        async def fake_descendants(session, spec_arg, root_fqn):
            return []

        monkeypatch.setattr(entity_csv_service, "_iter_descendants", fake_descendants)
        csv_text = await entity_csv_service.export(_session(), spec, "pg.prod")
        assert "sup3r-secret" not in csv_text
        assert "alice" not in csv_text
        assert "serviceType" in csv_text.splitlines()[0]
        assert "Postgres" in csv_text

    async def test_import_service_flat_upserts(self, monkeypatch):
        index = _index(monkeypatch)
        spec = SERVICE_SPECS["databaseService"]
        entity = ServiceEntity(
            name="pg.prod",
            fully_qualified_name="pg.prod",
            tenant_id="t1",
            payload={"displayName": "旧名", "serviceType": "Postgres"},
        )
        entity.id = "svc-1"
        entity.version = Decimal("0.1")
        index["pg.prod"] = entity
        csv_text = "name,parent,displayName,description,owner,tags\npg.prod,,新名,,,"
        report = await entity_csv_service.import_csv(_session(index), spec, "pg.prod", csv_text)
        assert report["updated"] == 1
        assert index["pg.prod"].payload["displayName"] == "新名"


@pytest.mark.unit
class TestDocumentationCsv:
    def test_glossary_template(self):
        text = entity_csv_service.documentation(GLOSSARY_SPEC)
        assert text.splitlines()[0] == "name,parent,displayName,description,status"

    def test_classification_template(self):
        text = entity_csv_service.documentation(CLASSIFICATION_SPEC)
        assert "mutuallyExclusive" in text.splitlines()[0]

    def test_term_template_matches_tree_columns(self):
        text = entity_csv_service.documentation(GLOSSARY_TERM_SPEC)
        assert text.splitlines()[0] == "name,parent,displayName,description,status"

    def test_flat_template(self):
        text = entity_csv_service.documentation(METRIC_SPEC)
        assert text.splitlines()[0] == "name,parent,displayName,description,owner,tags"

    def test_service_template_includes_service_type(self):
        text = entity_csv_service.documentation(SERVICE_SPECS["databaseService"])
        assert "serviceType" in text.splitlines()[0]
