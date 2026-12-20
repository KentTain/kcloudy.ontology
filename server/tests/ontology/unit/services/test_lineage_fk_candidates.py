"""FK→血缘候选服务单元测试（派生分类/批量确认/标注清理）"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from framework.tenant.context import TenantContext
import ontology.entities  # noqa: F401  填充实体注册表
from ontology.models.asset import TableEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.lineage import fk_candidate_service as fkc
from ontology.services.lineage import lineage_service as ls
from ontology.services.lineage.fk_candidate_service import fk_candidate_service


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


def _fk(fk_col: str, ref_col: str) -> dict:
    return {"constraintType": "FOREIGN_KEY", "columns": [fk_col], "referredColumns": [ref_col]}


def _table(fqn: str, table_id: str, constraints: list[dict] | None = None) -> TableEntity:
    entity = TableEntity(
        name=fqn.rsplit(".", 1)[-1],
        fully_qualified_name=fqn,
        tenant_id="t1",
        payload={"tableConstraints": constraints} if constraints else {},
    )
    entity.id = table_id
    return entity


def _list_session(tables: list[TableEntity], linked_pairs: list[tuple[str, str]]) -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    tables_result, edges_result = MagicMock(), MagicMock()
    tables_result.scalars.return_value.all.return_value = tables
    edges_result.all.return_value = [tuple(pair) for pair in linked_pairs]
    session.execute = AsyncMock(side_effect=[tables_result, edges_result])
    return session


@pytest.mark.unit
class TestListFkCandidates:
    async def test_classifies_new_linked_invalid(self):
        tables = [
            _table("pg.crm.customers", "tbl-customers"),
            _table("pg.crm.orders", "tbl-orders", [_fk("pg.crm.orders.customer_id", "pg.crm.customers.id")]),
            _table("pg.crm.selfref", "tbl-self", [_fk("pg.crm.selfref.parent_id", "pg.crm.selfref.parent_id")]),
            _table("pg.crm.cross", "tbl-cross", [_fk("pg.crm.cross.dept_id", "other.dept.departments.id")]),
            _table("pg.crm.orphan", "tbl-orphan", [_fk("pg.crm.orphan.ghost_id", "pg.crm.ghost.id")]),
        ]
        session = _list_session(tables, [("tbl-customers", "tbl-orders")])
        result = await fk_candidate_service.list_candidates(session, "pg")

        by_key = {c["key"]: c for c in result["candidates"]}
        assert result["service"] == "pg"
        assert by_key["pg.crm.customers|pg.crm.orders"]["status"] == "linked"
        assert by_key["pg.crm.selfref|pg.crm.selfref"]["status"] == "invalid"
        assert by_key["pg.crm.selfref|pg.crm.selfref"]["reason"] == "自引用外键（自环）"
        assert by_key["other.dept.departments|pg.crm.cross"]["status"] == "invalid"
        assert by_key["other.dept.departments|pg.crm.cross"]["reason"] == "跨服务引用"
        assert by_key["pg.crm.ghost|pg.crm.orphan"]["status"] == "invalid"
        assert by_key["pg.crm.ghost|pg.crm.orphan"]["reason"] == "被引用表未采集"
        assert result["summary"] == {"new": 0, "linked": 1, "invalid": 3}

    async def test_new_candidate_direction_and_columns(self):
        tables = [
            _table("pg.crm.customers", "tbl-customers"),
            _table("pg.crm.orders", "tbl-orders", [_fk("pg.crm.orders.customer_id", "pg.crm.customers.id")]),
        ]
        session = _list_session(tables, [])
        result = await fk_candidate_service.list_candidates(session, None)
        assert result["service"] is None
        candidate = result["candidates"][0]
        assert candidate["key"] == "pg.crm.customers|pg.crm.orders"
        assert candidate["status"] == "new"
        assert candidate["constraintColumns"] == ["pg.crm.orders.customer_id"]
        assert candidate["referredColumns"] == ["pg.crm.customers.id"]
        assert result["summary"] == {"new": 1, "linked": 0, "invalid": 0}

    async def test_merges_multiple_constraints_same_pair(self):
        tables = [
            _table("pg.crm.customers", "tbl-customers"),
            _table(
                "pg.crm.orders",
                "tbl-orders",
                [
                    _fk("pg.crm.orders.customer_id", "pg.crm.customers.id"),
                    _fk("pg.crm.orders.org_id", "pg.crm.customers.org_id"),
                ],
            ),
        ]
        session = _list_session(tables, [])
        result = await fk_candidate_service.list_candidates(session, "pg")
        assert len(result["candidates"]) == 1
        candidate = result["candidates"][0]
        assert candidate["constraintColumns"] == [
            "pg.crm.orders.customer_id",
            "pg.crm.orders.org_id",
        ]
        assert candidate["referredColumns"] == ["pg.crm.customers.id", "pg.crm.customers.org_id"]


@pytest.mark.unit
class TestConfirmFkCandidates:
    @pytest.fixture()
    def entity_index(self, monkeypatch):
        index = {
            "pg.crm.customers": _table("pg.crm.customers", "tbl-customers"),
            "pg.crm.orders": _table(
                "pg.crm.orders",
                "tbl-orders",
                [_fk("pg.crm.orders.customer_id", "pg.crm.customers.id")],
            ),
            "pg.crm.selfref": _table(
                "pg.crm.selfref",
                "tbl-self",
                [_fk("pg.crm.selfref.parent_id", "pg.crm.selfref.parent_id")],
            ),
        }

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return index.get(fqn)

        async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
            for entity in index.values():
                if entity.id == entity_id:
                    return entity
            return None

        monkeypatch.setattr(ls.EntityRepository, "get_by_fqn", fake_get_by_fqn)
        monkeypatch.setattr(ls.EntityRepository, "get_by_id", fake_get_by_id)
        return index

    def _session(self) -> AsyncMock:
        session = AsyncMock()
        session.add = MagicMock()
        session.info = {}
        result = MagicMock()
        result.scalars.return_value.first.return_value = None
        session.execute.return_value = result
        return session

    async def test_confirm_creates_with_server_rederived_annotation(self, entity_index):
        session = self._session()
        result = await fk_candidate_service.confirm_candidates(
            session, [{"fromFqn": "pg.crm.customers", "toFqn": "pg.crm.orders",
                       "constraintColumns": ["客户端伪造列"]}]
        )
        assert result["summary"] == {"created": 1, "merged": 0, "error": 0}
        assert result["results"][0]["result"] == "created"
        edge = session.add.call_args[0][0]
        annotation = edge.edge_json["fkConstraint"]
        assert annotation["constraintColumns"] == ["pg.crm.orders.customer_id"]
        assert annotation["referredColumns"] == ["pg.crm.customers.id"]
        assert "derivedAt" in annotation
        assert edge.edge_json["description"] == fkc.FK_DERIVED_DESCRIPTION
        assert edge.edge_json["source"] == "Manual"

    async def test_confirm_merges_existing_fk_derived_edge(self, entity_index):
        existing = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={
                "source": "Manual",
                "sqlQuery": "SELECT 1",
                "fkConstraint": {"constraintColumns": ["旧列"], "referredColumns": ["旧列"], "derivedAt": 1},
            },
            tenant_id="t1",
        )
        session = self._session()
        result_mock = MagicMock()
        result_mock.scalars.return_value.first.return_value = existing
        session.execute.return_value = result_mock

        result = await fk_candidate_service.confirm_candidates(
            session, [{"fromFqn": "pg.crm.customers", "toFqn": "pg.crm.orders"}]
        )
        assert result["summary"] == {"created": 0, "merged": 1, "error": 0}
        assert existing.edge_json["fkConstraint"]["referredColumns"] == ["pg.crm.customers.id"]
        assert existing.edge_json["sqlQuery"] == "SELECT 1"  # 未传字段保留

    async def test_confirm_refuses_non_fk_derived_edge(self, entity_index):
        existing = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={"source": "PipelineLineage", "sqlQuery": "SELECT 1"},
            tenant_id="t1",
        )
        session = self._session()
        result_mock = MagicMock()
        result_mock.scalars.return_value.first.return_value = existing
        session.execute.return_value = result_mock

        result = await fk_candidate_service.confirm_candidates(
            session, [{"fromFqn": "pg.crm.customers", "toFqn": "pg.crm.orders"}]
        )
        assert result["summary"]["error"] == 1
        assert "非外键派生" in result["results"][0]["detail"]
        # 手工/管线边原值不被覆盖污染
        assert existing.edge_json == {"source": "PipelineLineage", "sqlQuery": "SELECT 1"}

    async def test_confirm_stale_candidate_rejected(self, entity_index):
        session = self._session()
        result = await fk_candidate_service.confirm_candidates(
            session, [{"fromFqn": "pg.crm.orders", "toFqn": "pg.crm.customers"}]
        )
        assert result["summary"]["error"] == 1
        assert result["results"][0]["result"] == "error"
        assert "候选已失效" in result["results"][0]["detail"]

    async def test_confirm_missing_entity_rejected(self, entity_index):
        session = self._session()
        result = await fk_candidate_service.confirm_candidates(
            session, [{"fromFqn": "pg.crm.ghost", "toFqn": "pg.crm.orders"}]
        )
        assert result["summary"]["error"] == 1

    async def test_confirm_self_loop_rejected(self, entity_index):
        session = self._session()
        result = await fk_candidate_service.confirm_candidates(
            session, [{"fromFqn": "pg.crm.selfref", "toFqn": "pg.crm.selfref"}]
        )
        assert result["summary"]["error"] == 1
        assert result["results"][0]["result"] == "error"

    async def test_confirm_empty_candidates_400(self, entity_index):
        session = self._session()
        with pytest.raises(Exception):
            await fk_candidate_service.confirm_candidates(session, [])


@pytest.mark.unit
class TestRemoveFkEdges:
    async def test_remove_reports_rowcount(self):
        session = AsyncMock()
        session.info = {}
        result = MagicMock()
        result.rowcount = 3
        session.execute.return_value = result
        removed = await fk_candidate_service.remove_fk_edges(session, None)
        assert removed == {"removed": 3}
        # DELETE 不受租户拦截器自动过滤（仅介入 SELECT），必须显式带 tenant_id 条件
        stmt = session.execute.call_args[0][0]
        assert "tenant_id" in str(stmt.compile())

    async def test_remove_scoped_to_current_tenant(self):
        session = AsyncMock()
        session.info = {}
        result = MagicMock()
        result.rowcount = 0
        session.execute.return_value = result
        await fk_candidate_service.remove_fk_edges(session, "pg")
        stmt = session.execute.call_args[0][0]
        compiled = str(stmt.compile())
        assert "tenant_id" in compiled

    async def test_remove_with_service_filter(self):
        session = AsyncMock()
        session.info = {}
        result = MagicMock()
        result.rowcount = 1
        session.execute.return_value = result
        removed = await fk_candidate_service.remove_fk_edges(session, "pg")
        assert removed == {"removed": 1}
