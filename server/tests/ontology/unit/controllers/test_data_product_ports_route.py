"""数据产品端口路由契约单测

验证三项与前端 DataProductInputOutputPortsTab 对齐的契约：
1. PUT inputPorts/outputPorts add/remove 同时兼容裸数组 list[dict] 与 OM BulkAssets {"assets": [...]}
2. GET inputPorts/outputPorts 的 limit 参数放宽至 1000（端口血缘一次拉取）
3. 端口读面将 {id, type} 浅引用补全为含 name/fullyQualifiedName/entityType 的实体摘要
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from ontology.controllers.entity import governance_data_plane_controller as ctrl


def _build_client(monkeypatch) -> TestClient:
    app = FastAPI()
    app.include_router(ctrl.router, prefix="/ontology/api/v1")

    async def _fake_session():
        yield AsyncMock()

    app.dependency_overrides[get_db_session] = _fake_session
    return TestClient(app)


@pytest.mark.unit
class TestDataProductPortsContract:
    def test_extract_port_refs_accepts_list_and_bulk_envelope(self):
        refs = [{"id": "t-1", "type": "table"}]
        assert ctrl._extract_port_refs(refs) == refs
        assert ctrl._extract_port_refs({"assets": refs}) == refs
        assert ctrl._extract_port_refs({}) == []

    def test_put_ports_accepts_bulk_assets_envelope_and_bare_list(self, monkeypatch):
        captured: list[tuple[str, str, bool, list[dict]]] = []

        async def _fake_apply(_session, key, direction, remove, refs):
            captured.append((key, direction, remove, refs))
            return {"id": "dp-1", "inputPorts": refs, "outputPorts": []}

        monkeypatch.setattr(ctrl, "_apply_ports", _fake_apply)
        client = _build_client(monkeypatch)

        refs = [{"id": "t-1", "type": "table"}]
        r1 = client.put("/ontology/api/v1/dataProducts/HR.hr_core_assets/inputPorts/add", json={"assets": refs})
        assert r1.status_code == 200

        r2 = client.put("/ontology/api/v1/dataProducts/HR.hr_core_assets/outputPorts/add", json=refs)
        assert r2.status_code == 200

        assert captured == [
            ("HR.hr_core_assets", "in", False, refs),
            ("HR.hr_core_assets", "out", False, refs),
        ]

    def test_list_ports_allows_limit_1000_and_enriches_entity_fields(self, monkeypatch):
        product = SimpleNamespace(id="dp-1", fully_qualified_name="HR.hr_core_assets")
        monkeypatch.setattr(ctrl, "_resolve_product", AsyncMock(return_value=product))
        monkeypatch.setattr(
            ctrl.data_plane_service,
            "list_product_ports",
            AsyncMock(return_value=[{"id": "t-1", "type": "table"}]),
        )

        fake_entity = SimpleNamespace(
            id="t-1",
            name="attendance_records",
            fully_qualified_name="hr-lab.ai_platform.hr.attendance_records",
            payload={"name": "attendance_records", "fullyQualifiedName": "hr-lab.ai_platform.hr.attendance_records"},
        )
        monkeypatch.setattr(
            ctrl,
            "EntityRepository",
            lambda _spec: SimpleNamespace(get_by_id=AsyncMock(return_value=fake_entity)),
        )
        monkeypatch.setattr(
            ctrl,
            "entity_to_om_dict",
            lambda e: {
                "id": e.id,
                "name": e.name,
                "fullyQualifiedName": e.fully_qualified_name,
            },
        )

        client = _build_client(monkeypatch)
        resp = client.get("/ontology/api/v1/dataProducts/name/HR.hr_core_assets/inputPorts?limit=1000&offset=0")
        assert resp.status_code == 200
        body = resp.json()
        assert body["paging"]["total"] == 1
        assert body["data"] == [
            {
                "id": "t-1",
                "name": "attendance_records",
                "fullyQualifiedName": "hr-lab.ai_platform.hr.attendance_records",
                "entityType": "table",
                "type": "table",
            }
        ]
