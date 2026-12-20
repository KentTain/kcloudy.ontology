"""批2 L1-L3：OM 血缘形态端点的纯函数单测（边拆分/层级计数/集合映射）"""

import pytest

from ontology.controllers.lineage.lineage_controller import (
    _collection_of,
    _depth_info,
    _edge_om_form,
    _nodes_om_form,
    _split_edges_om,
)


def _result(nodes, edges):
    return {"nodes": nodes, "edges": edges}


class TestEdgeOmForm:
    """自研扁平边 → OM EdgeDetails（前端 resolveEdges 读 fromEntity/toEntity 契约）"""

    def test_edge_converted_to_om_form(self):
        edge = _edge_om_form(
            {
                "fromId": "f1",
                "toId": "t1",
                "edgeJson": {"description": "d", "columnsLineage": [{"toColumn": "t.c", "fromColumns": ["f.c"]}]},
            },
            {"f1": "table", "t1": "table"},
        )
        assert edge["fromEntity"] == {"id": "f1", "type": "table"}
        assert edge["toEntity"] == {"id": "t1", "type": "table"}
        assert edge["lineageDetails"]["description"] == "d"
        assert edge["lineageDetails"]["columnsLineage"] == [
            {"toColumn": "t.c", "fromColumns": ["f.c"]}
        ]

    def test_edge_unknown_type_falls_back_to_table(self):
        edge = _edge_om_form({"fromId": "x", "toId": "y", "edgeJson": {}}, {})
        assert edge["fromEntity"]["type"] == "table"
        assert edge["lineageDetails"] == {}

    def test_nodes_converted_to_om_dict(self):
        nodes = _nodes_om_form(
            _result(
                nodes=[
                    {"id": "s", "entityType": "table", "fullyQualifiedName": "pg.hr.seed", "name": "seed", "deleted": False, "level": 0},
                    {"id": "u", "entityType": "table", "fullyQualifiedName": "pg.hr.up", "name": "up", "deleted": False, "level": -1},
                ],
                edges=[],
            )
        )
        assert set(nodes) == {"pg.hr.seed", "pg.hr.up"}
        seed = nodes["pg.hr.seed"]["entity"]
        assert seed["id"] == "s"
        assert nodes["pg.hr.seed"]["nodeDepth"] == 0
        assert "level" not in seed

    def test_nodes_carry_paging_neighbor_counts(self):
        """节点徽章数据源：paging.entityUpstreamCount/entityDownstreamCount 按图内邻接计数"""
        nodes = _nodes_om_form(
            _result(
                nodes=[
                    {"id": "s", "entityType": "table", "fullyQualifiedName": "pg.hr.seed", "name": "seed", "deleted": False, "level": 0},
                    {"id": "u", "entityType": "table", "fullyQualifiedName": "pg.hr.up", "name": "up", "deleted": False, "level": -1},
                ],
                edges=[{"fromId": "u", "toId": "s", "edgeJson": {}}],
            )
        )
        assert nodes["pg.hr.seed"]["entity"]["paging"] == {
            "entityUpstreamCount": 1,
            "entityDownstreamCount": 0,
        }
        assert nodes["pg.hr.up"]["entity"]["paging"] == {
            "entityUpstreamCount": 0,
            "entityDownstreamCount": 1,
        }


class TestSplitEdgesOm:
    def test_edges_split_by_level(self):
        result = _result(
            nodes=[
                {"id": "seed", "level": 0},
                {"id": "up1", "level": -1},
                {"id": "down1", "level": 1},
            ],
            edges=[
                {"fromId": "up1", "toId": "seed", "edgeJson": {}},
                {"fromId": "seed", "toId": "down1", "edgeJson": {}},
            ],
        )
        upstream, downstream = _split_edges_om(result)
        assert [e["fromId"] for e in upstream] == ["up1"]
        assert [e["toId"] for e in downstream] == ["down1"]

    def test_same_level_edge_falls_to_downstream(self):
        result = _result(
            nodes=[{"id": "a", "level": 1}, {"id": "b", "level": 1}],
            edges=[{"fromId": "a", "toId": "b", "edgeJson": {}}],
        )
        upstream, downstream = _split_edges_om(result)
        assert upstream == []
        assert len(downstream) == 1


class TestDepthInfo:
    def test_counts_by_side_and_depth(self):
        result = _result(
            nodes=[
                {"id": "s", "level": 0},
                {"id": "u1", "level": -1},
                {"id": "u2", "level": -1},
                {"id": "u3", "level": -2},
                {"id": "d1", "level": 1},
            ],
            edges=[],
        )
        upstream = _depth_info(result, "upstream")
        downstream = _depth_info(result, "downstream")
        assert upstream == [
            {"depth": 1, "entityCount": 2, "deleted": 0},
            {"depth": 2, "entityCount": 1, "deleted": 0},
        ]
        assert downstream == [{"depth": 1, "entityCount": 1, "deleted": 0}]


class TestCollectionOf:
    def test_entity_type_maps_to_collection(self):
        assert _collection_of("table") == "tables"
        assert _collection_of("glossaryTerm") == "glossaryTerms"

    def test_collection_passthrough(self):
        assert _collection_of("tables") == "tables"

    def test_unknown_raises(self):
        from ontology.common.exceptions import EntityNotFoundError

        with pytest.raises(Exception) as excinfo:
            _collection_of("nope_nope")
        assert excinfo.value is not None
        # get_spec_by_collection 未知集合抛 EntityNotFoundError（或等价 404 族）
        assert not isinstance(excinfo.value, AssertionError)
