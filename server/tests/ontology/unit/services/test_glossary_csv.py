"""glossary CSV 导入导出单元测试（dryRun/原子/逐行错误报告）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.models.glossary import GlossaryEntity, GlossaryTermEntity
from ontology.services.entity import csv_service as csv_module
from ontology.services.entity.csv_service import entity_csv_service
from ontology.services.glossary.glossary_csv_service import (
    CsvImportError,
    glossary_csv_service,
)


def _glossary(fqn="crm") -> GlossaryEntity:
    entity = GlossaryEntity(name=fqn, fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = "glossary-1"
    entity.version = Decimal("0.1")
    return entity


def _term(fqn: str, status="Draft") -> GlossaryTermEntity:
    segments = fqn.split(".")
    payload = {"displayName": fqn, "description": "d", "status": status}
    if len(segments) > 2:
        payload["parent"] = {"fullyQualifiedName": ".".join(segments[:-1])}
    entity = GlossaryTermEntity(
        name=segments[-1],
        fully_qualified_name=fqn,
        tenant_id="t1",
        payload=payload,
    )
    entity.id = f"term-{fqn}"
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def fqn_index(monkeypatch):
    index: dict[str, object] = {"crm": _glossary()}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    monkeypatch.setattr(csv_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    return index


def _session(fqn_index: dict | None = None):
    session = AsyncMock()
    session.add = MagicMock()
    if fqn_index is not None:
        def _register_entity(entity):
            fqn = getattr(entity, "fully_qualified_name", None)
            if fqn and not hasattr(entity, "entity_id"):
                fqn_index[fqn] = entity

        session.add.side_effect = _register_entity
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestExportGlossary:
    async def test_export_contains_header_and_rows_sorted(self, fqn_index, monkeypatch):
        terms = [_term("crm.customer"), _term("crm.customer.vip"), _term("crm.order")]

        async def fake_iter(session, glossary_fqn):
            return terms

        monkeypatch.setattr(entity_csv_service, "_iter_glossary_terms", fake_iter)
        csv_text = await glossary_csv_service.export_glossary(_session(), "crm")
        lines = csv_text.strip().splitlines()
        assert lines[0] == "name,parent,displayName,description,status"
        # FQN 序：父先于子（crm.customer < crm.customer.vip < crm.order）
        assert lines[1].startswith("customer,crm")
        assert lines[2].startswith("vip,crm.customer")
        assert lines[3].startswith("order,crm")

    async def test_export_missing_glossary(self, fqn_index):
        with pytest.raises(EntityNotFoundError):
            await glossary_csv_service.export_glossary(_session(), "ghost")


@pytest.mark.unit
class TestImportGlossary:
    _CSV = "\n".join(
        [
            "name,parent,displayName,description,status",
            "customer,,客户,客户主数据,Draft",
            "vip,crm.customer,VIP,重要客户,Draft",
        ]
    )

    async def test_import_dry_run_creates_nothing(self, fqn_index):
        session = _session()
        report = await glossary_csv_service.import_glossary(
            session, "crm", self._CSV, dry_run=True
        )
        assert report["dryRun"] is True
        assert report["created"] == 2
        session.add.assert_not_called()

    async def test_import_valid_creates_in_order(self, fqn_index):
        session = _session(fqn_index)
        report = await glossary_csv_service.import_glossary(session, "crm", self._CSV)
        assert report["created"] == 2
        added = [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], GlossaryTermEntity)]
        assert [e.fully_qualified_name for e in added] == ["crm.customer", "crm.customer.vip"]

    async def test_import_missing_parent_reports_row(self, fqn_index):
        csv_text = "name,parent,displayName,description,status\nx,crm.ghost,,,"
        session = _session()
        with pytest.raises(CsvImportError) as exc_info:
            await glossary_csv_service.import_glossary(session, "crm", csv_text)
        assert exc_info.value.errors[0]["row"] == 2
        session.add.assert_not_called()

    async def test_import_duplicate_in_file_reports_row(self, fqn_index):
        csv_text = "\n".join(
            ["name,parent,displayName,description,status", "a,,,,", "a,,,,"]
        )
        session = _session()
        with pytest.raises(CsvImportError) as exc_info:
            await glossary_csv_service.import_glossary(session, "crm", csv_text)
        assert exc_info.value.errors[0]["row"] == 3

    async def test_import_existing_db_term_reports_row(self, fqn_index):
        fqn_index["crm.a"] = _term("crm.a")
        csv_text = "name,parent,displayName,description,status\na,,,,"
        session = _session()
        with pytest.raises(CsvImportError) as exc_info:
            await glossary_csv_service.import_glossary(session, "crm", csv_text)
        assert exc_info.value.errors[0]["row"] == 2
        session.add.assert_not_called()

    async def test_import_missing_glossary(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await glossary_csv_service.import_glossary(
                session, "ghost", self._CSV, dry_run=True
            )
