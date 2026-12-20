"""RDF 资源面服务单元测试（批 E）

序列化格式矩阵、写动词拒入、inference 枚举校验、只读 SPARQL 执行经 stub
fuseki 替身（无真库依赖）。集成面（实体序列化往返/血缘/诊断）见同目录
integration。
"""

import pytest

from ontology.common.exceptions import EntityValidationError
from ontology.services.graph.rdf_resource_service import RdfResourceService

_SERVICE = RdfResourceService()


class TestWriteVerbGuard:
    @pytest.mark.parametrize(
        "sparql",
        [
            "INSERT DATA { <urn:a> <urn:b> <urn:c> }",
            "DELETE WHERE { ?s ?p ?o }",
            "LOAD <http://x> INTO GRAPH <urn:g>",
            "CLEAR GRAPH <urn:g>",
            "SELECT * WHERE { ?s ?p ?o }; DROP GRAPH <urn:g>",
        ],
    )
    def test_write_verbs_rejected(self, sparql):
        with pytest.raises(EntityValidationError, match="写动词"):
            _SERVICE._reject_write_verbs(sparql)

    def test_read_query_passes(self):
        _SERVICE._reject_write_verbs("SELECT * WHERE { ?s ?p ?o } ORDER BY ?s")


class TestInferenceAndFormatValidation:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("inference", ["none", "rdfs", "owl"])
    async def test_inference_modes_accepted(self, inference, monkeypatch):
        class _Stub:
            async def query(self, sparql):
                return {"results": {"bindings": []}}

        monkeypatch.setattr(
            "ontology.services.graph.rdf_resource_service.get_fuseki_client",
            lambda: _Stub(),
        )
        result = await _SERVICE.execute_read("SELECT * WHERE { ?s ?p ?o }", inference=inference)
        assert result["inference"] == inference

    async def test_unknown_inference_rejected(self):
        with pytest.raises(EntityValidationError, match="inference"):
            await _SERVICE.execute_read("SELECT 1", inference="hermit")

    async def test_unknown_read_format_rejected(self):
        with pytest.raises(EntityValidationError, match="格式"):
            await _SERVICE.execute_read("SELECT 1 WHERE {}", fmt="yaml")

    def test_unknown_serialization_format_rejected(self):
        import asyncio

        with pytest.raises(EntityValidationError, match="格式"):
            asyncio.run(_SERVICE.serialize_entity(None, "table", "x", "yaml"))


class TestDatasetProbe:
    async def test_probe_degrades_when_admin_unreachable(self, monkeypatch):
        import httpx

        class _Fail:
            async def get(self, url):
                raise httpx.ConnectError("down")

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

        monkeypatch.setattr("ontology.services.graph.rdf_resource_service.httpx.AsyncClient", lambda **kw: _Fail())
        result = await _SERVICE.probe_dataset_graphs()
        assert result["status"] == "unknown"
        assert result["unionDefaultGraph"] is None
