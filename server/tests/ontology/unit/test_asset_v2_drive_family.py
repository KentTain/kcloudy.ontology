"""P3-B Drive 族资产单元测试（file/directory/spreadsheet/worksheet）

覆盖：四集合注册与权限资源、12 权限码声明、create schema 特征字段
（合法透传 + 枚举非法 400）、资产工厂父类型白名单（非法 400 / 合法挂载
FQN 派生 / 父不存在 404）、RESERVED_PAYLOAD_KEYS 出站剥除与显式 fields 回读。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import metadata_ingestion.entities  # noqa: F401  服务族 spec 归 mi（消除收集顺序依赖）
import pytest

import ontology.entities  # noqa: F401  # import 即登记注册表
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.module import OntologyModule
from ontology.registry import get_spec_by_collection
from ontology.services.asset import asset_service as asset_service_module
from ontology.services.asset.asset_service import asset_service
from ontology.services.entity.entity_serializer import (
    RESERVED_PAYLOAD_KEYS,
    entity_to_om_dict,
)

DRIVE_FOUR = [
    ("files", "file", "file"),
    ("directories", "directory", "directory"),
    ("spreadsheets", "spreadsheet", "spreadsheet"),
    ("worksheets", "worksheet", "worksheet"),
]


@pytest.fixture(autouse=True)
def _tenant_context():
    TenantContext.set_tenant_id("tenant-1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestDriveFamilyRegistered:
    @pytest.mark.parametrize(("collection", "entity_type", "resource"), DRIVE_FOUR)
    def test_spec_registered(self, collection, entity_type, resource):
        spec = get_spec_by_collection(collection)
        assert spec.entity_type == entity_type
        assert spec.permission_resource == resource

    def test_permission_codes_declared(self):
        definition = OntologyModule().get_module_definition()
        codes = {permission.code for permission in definition.permissions}
        # MI 底座化批 C2：服务/管线三对码迁 meta（113 → 107）
        assert len(definition.permissions) == 107
        for resource in ("file", "directory", "spreadsheet", "worksheet"):
            for action in ("read", "write", "delete"):
                assert f"ontology:{resource}:{action}" in codes

    def test_create_schemas_present(self):
        from ontology.schemas.asset.assets_v2.create_schemas import V2_ASSET_CREATE_SCHEMAS

        for _collection, entity_type, _resource in DRIVE_FOUR:
            assert entity_type in V2_ASSET_CREATE_SCHEMAS


@pytest.mark.unit
class TestCreateSchemaFeatures:
    def test_file_features_passthrough(self):
        from ontology.schemas.asset.assets_v2.create_schemas import V2_ASSET_CREATE_SCHEMAS

        schema = V2_ASSET_CREATE_SCHEMAS["file"](
            name="report.pdf",
            parent="svc.dir",
            fileType="PDF",
            mimeType="application/pdf",
            size=1024,
            documentFileId="doc-1",
            documentLibraryId="lib-1",
            documentFolderPath="/a/b",
        )
        assert schema.fileType == "PDF"
        assert schema.size == 1024

    def test_file_enum_rejected(self):
        from ontology.schemas.asset.assets_v2.create_schemas import V2_ASSET_CREATE_SCHEMAS

        with pytest.raises(Exception):
            V2_ASSET_CREATE_SCHEMAS["file"](name="x", parent="d", fileType="NoSuch")

    def test_directory_types_rejected(self):
        from ontology.schemas.asset.assets_v2.create_schemas import V2_ASSET_CREATE_SCHEMAS

        with pytest.raises(Exception):
            V2_ASSET_CREATE_SCHEMAS["directory"](name="x", parent="svc", directoryType="NoSuch")

    def test_worksheet_features(self):
        from ontology.schemas.asset.assets_v2.create_schemas import V2_ASSET_CREATE_SCHEMAS

        schema = V2_ASSET_CREATE_SCHEMAS["worksheet"](
            name="sheet1", parent="svc.dir.book", rowCount=10, columnCount=4
        )
        assert schema.rowCount == 10


def _parent_row(entity_type: str, fqn: str):
    """构造共享单表父行（含 entity_type 供白名单断言）"""
    from ontology.models.asset import OmAssetEntity

    row = MagicMock(spec=OmAssetEntity)
    row.entity_type = entity_type
    row.fully_qualified_name = fqn
    row.name = fqn.rsplit(".", 1)[-1]
    return row


class _StubRepo:
    """按 (集合→entity_type) 隔离的父容器仓储替身：模拟共享表类型过滤，
    FQN 仅在集合与行 entity_type 匹配时返回（与 _type_scoped 语义一致）"""

    _COLLECTION_TYPE = {
        "driveServices": "driveService",
        "directories": "directory",
        "files": "file",
        "spreadsheets": "spreadsheet",
        "worksheets": "worksheet",
        "charts": "chart",
    }

    def __init__(self, rows: dict[str, object]):
        self._rows = rows

    async def get_by_fqn(self, session, fqn):
        collection = self.spec.collection_path
        expected = self._COLLECTION_TYPE.get(collection)
        row = self._rows.get(fqn)
        if row is not None and getattr(row, "entity_type", None) == expected:
            return row
        return None


def _install_repo(monkeypatch, rows):
    class Repo(_StubRepo):
        def __init__(self, spec):
            super().__init__(rows)
            self.spec = spec

    monkeypatch.setattr(asset_service_module, "EntityRepository", Repo)


@pytest.mark.unit
class TestParentWhitelist:
    @pytest.fixture
    def service(self):
        return asset_service

    async def test_file_on_chart_rejected(self, monkeypatch, service):
        """file 挂 chart：父类型越界 400（验收 3）"""
        chart = _parent_row("chart", "dash.chartA")
        _install_repo(monkeypatch, {"dash.chartA": chart})
        with pytest.raises(EntityValidationError):
            await service.create_asset_v2(
                "file", None, {"name": "f", "parent": "dash.chartA"}
            )

    async def test_file_on_directory_ok_fqn_derived(self, monkeypatch, service):
        """file 挂 directory：合法挂载，FQN = 父 FQN.name，payload 留父引用与源引用"""
        directory = _parent_row("directory", "svc.documents")
        _install_repo(monkeypatch, {"svc.documents": directory})
        repo_stub = AsyncMock()
        repo_stub.create = AsyncMock(return_value=MagicMock())
        monkeypatch.setattr(service, "v2_repository_for", lambda _t: repo_stub)

        row = await service.create_asset_v2(
            "file",
            None,
            {"name": "report.pdf", "parent": "svc.documents", "documentFileId": "doc-1"},
        )
        assert row is not None
        kwargs = repo_stub.create.call_args.kwargs
        assert kwargs["fully_qualified_name"] == "svc.documents.report.pdf"
        assert kwargs["payload"]["documentFileId"] == "doc-1"
        assert kwargs["payload"]["directory"]["fullyQualifiedName"] == "svc.documents"

    async def test_directory_on_drive_service_uses_service_field(self, monkeypatch, service):
        """directory 挂 driveService：父引用写 payload.service（OM service 字段）"""
        drive = _parent_row("driveService", "sftp-main")
        _install_repo(monkeypatch, {"sftp-main": drive})
        repo_stub = AsyncMock()
        repo_stub.create = AsyncMock(return_value=MagicMock())
        monkeypatch.setattr(service, "v2_repository_for", lambda _t: repo_stub)

        await service.create_asset_v2("directory", None, {"name": "sub", "parent": "sftp-main"})
        kwargs = repo_stub.create.call_args.kwargs
        assert kwargs["payload"]["service"]["fullyQualifiedName"] == "sftp-main"

    async def test_directory_on_chart_rejected(self, monkeypatch, service):
        """directory 只接受 driveService/directory，挂 chart 400"""
        chart = _parent_row("chart", "dash.chartA")
        _install_repo(monkeypatch, {"dash.chartA": chart})
        with pytest.raises(EntityValidationError):
            await service.create_asset_v2("directory", None, {"name": "d", "parent": "dash.chartA"})

    async def test_missing_parent_404(self, monkeypatch, service):
        _install_repo(monkeypatch, {})
        with pytest.raises(EntityNotFoundError):
            await service.create_asset_v2("file", None, {"name": "f", "parent": "ghost/dir"})


@pytest.mark.unit
class TestReservedPayloadStrip:
    def test_document_refs_stripped_by_default(self):
        from ontology.models.asset import OmAssetEntity

        entity = MagicMock(spec=OmAssetEntity)
        entity.id = "e1"
        entity.name = "report.pdf"
        entity.fully_qualified_name = "svc.dir.report.pdf"
        entity.version = Decimal("0.1")
        entity.deleted = False
        entity.payload = {
            "fileType": "PDF",
            "documentFileId": "doc-1",
            "documentLibraryId": "lib-1",
            "documentFolderPath": "/a/b",
        }

        result = entity_to_om_dict(entity)
        assert "documentFileId" not in result
        assert "documentLibraryId" not in result
        assert "documentFolderPath" not in result
        assert result["fileType"] == "PDF"

    def test_document_refs_read_back_with_fields(self):
        """显式 fields 请求回读三键（「查看源文件」动作消费路径）"""
        from ontology.models.asset import OmAssetEntity

        entity = MagicMock(spec=OmAssetEntity)
        entity.id = "e1"
        entity.name = "report.pdf"
        entity.fully_qualified_name = "svc.dir.report.pdf"
        entity.version = Decimal("0.1")
        entity.deleted = False
        entity.payload = {"documentFileId": "doc-1"}

        result = entity_to_om_dict(entity, fields={"documentFileId"})
        assert result["documentFileId"] == "doc-1"

    def test_terms_stripped_by_default(self):
        """terms（术语挂载边检索键）出站剥除：vendored Table extra_forbid 须剥除；
        前端「术语」tab 走 tags 通道与 termSuggestions API，不读此键"""
        from ontology.models.asset import OmAssetEntity

        entity = MagicMock(spec=OmAssetEntity)
        entity.id = "e1"
        entity.name = "employees"
        entity.fully_qualified_name = "svc.hr.employees"
        entity.version = Decimal("0.1")
        entity.deleted = False
        entity.payload = {
            "columns": [{"name": "employee_no"}],
            "terms": [{"id": "term-1", "fullyQualifiedName": "hr-open.HR.Workforce.Employee"}],
        }

        result = entity_to_om_dict(entity)
        assert "terms" not in result
        assert result["columns"] == [{"name": "employee_no"}]

    def test_reserved_keys_superset(self):
        assert {"pinyin", "odcsDataContractFqn", "documentFileId", "terms"} <= RESERVED_PAYLOAD_KEYS
