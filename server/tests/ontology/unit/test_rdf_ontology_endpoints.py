"""批3b Gv6：RDF 本体面纯函数单测（RelationCategory 映射 + Turtle/JSON-LD 序列化）"""

from ontology.controllers.graph.rdf_ontology_controller import (
    _graph_to_jsonld,
    _graph_to_turtle,
    _relation_category,
)


class TestRelationCategory:
    def test_hierarchical_predicates(self):
        assert _relation_category("http://www.w3.org/2004/02/skos/core#broader") == "Hierarchical"
        assert _relation_category("http://www.w3.org/2004/02/skos/core#narrower") == "Hierarchical"

    def test_equivalence_predicates(self):
        assert _relation_category("http://www.w3.org/2004/02/skos/core#exactMatch") == "Equivalence"

    def test_associative_and_missing(self):
        assert _relation_category("http://open-metadata.org/ontology#antonymOf") == "Associative"
        assert _relation_category(None) == "Associative"


class TestSerialization:
    GRAPH = {
        "nodes": [
            {
                "id": "t1",
                "name": "订单",
                "label": "订单",
                "type": "glossaryTerm",
                "description": "订单术语",
            }
        ],
        "edges": [{"from": "t1", "to": "t2", "relationType": "hypernymOf"}],
    }

    def test_turtle_shape(self):
        turtle = _graph_to_turtle(self.GRAPH)
        assert turtle.startswith("@prefix om:")
        assert 'rdfs:label "订单"' in turtle
        assert 'dct:description "订单术语"' in turtle
        assert 'om:relationType "hypernymOf"' in turtle

    def test_jsonld_shape(self):
        doc = _graph_to_jsonld(self.GRAPH)
        assert doc["@graph"][0]["@type"] == "om:glossaryTerm"
        assert doc["@graph"][0]["rdfs:label"] == "订单"

    def test_empty_graph(self):
        assert _graph_to_turtle({"nodes": [], "edges": []}).startswith("@prefix")
        assert _graph_to_jsonld({"nodes": [], "edges": []})["@graph"] == []
