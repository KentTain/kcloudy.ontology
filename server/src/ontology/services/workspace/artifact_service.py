"""本体文件库服务（T19，对齐 fork OntologyWorkspaceService workspace/artifacts）

工件元数据（om:OntologyArtifact + om:sourceContent）写工作区图；源文件解析
三元组写独立内容图 `{workspaceGraph}/artifact/{artifactId}`——不发布进共享
图（fork 同立场：解析产物供语义检索，非 TBox 生效面）。解析校验借 Fuseki
GSP PUT 服务端按 Content-Type 解析（零 Python 端 RDF 依赖）：先写元数据，
PUT 失败回滚元数据并抛 400。版本快照：更新前把当前版本落为不可变历史行
（om:OntologyArtifactVersion），乐观锁 expectedVersion 不符抛 409。

Jena 6.2 拆请求约束同工作区域其余服务；PUT 与元数据写非原子（尽力回滚）。
"""

import uuid
from datetime import datetime, timezone
from typing import Any

import httpx


from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import current_workspace_graph
from ontology.services.workspace.model_service import (
    OM_NAMESPACE,
    RESOURCE_BASE,
    _require_text,
    _validate_id,
)

_MEDIA_TYPES = {
    "TURTLE": "text/turtle",
    "RDFXML": "application/rdf+xml",
    "JSONLD": "application/ld+json",
    "NTRIPLES": "application/n-triples",
}

_EXTENSIONS = {
    "TURTLE": "ttl",
    "RDFXML": "rdf",
    "JSONLD": "jsonld",
    "NTRIPLES": "nt",
}

_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    f"PREFIX om: <https://kcloudy.ai/ontology/>\n"
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _escape_content(text: str) -> str:
    """SPARQL 单行字面量转义——文件内容含换行/制表（model_service._escape 不覆盖）"""
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r\n", "\\n")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )


def _optional_text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _require_format(value: Any) -> str:
    fmt = str(value or "TURTLE").upper()
    if fmt not in _MEDIA_TYPES:
        raise EntityValidationError("format 须为 TURTLE/RDFXML/JSONLD/NTRIPLES 之一")
    return fmt


def _artifact_graph(graph: str, artifact_id: str) -> str:
    return f"{graph}/artifact/{artifact_id}"


def _artifact_triples(
    uri: str,
    artifact_id: str,
    name: str | None,
    artifact_type: str,
    fmt: str,
    version: int,
    content: str,
    updated_at: str,
) -> str:
    lines = [
        "rdf:type om:OntologyArtifact",
        'om:workspaceKind "ARTIFACT"',
        f'om:artifactId "{artifact_id}"',
        f'om:artifactType "{_escape_content(artifact_type)}"',
        f'om:format "{fmt}"',
        f"om:version {int(version)}",
        f'om:sourceContent "{_escape_content(content)}"',
        f'om:updatedAt "{updated_at}"',
    ]
    if name:
        lines.append(f'om:name "{_escape_content(name)}"')
    return f"<{uri}> " + " ;\n".join(lines) + " ."


def _version_triples(
    uri: str, artifact_id: str, fmt: str, version: int, content: str, updated_at: str
) -> str:
    lines = [
        "rdf:type om:OntologyArtifactVersion",
        'om:workspaceKind "ARTIFACT_VERSION"',
        f'om:artifactId "{artifact_id}"',
        f'om:format "{fmt}"',
        f"om:version {int(version)}",
        f'om:sourceContent "{_escape_content(content)}"',
        f'om:updatedAt "{updated_at}"',
    ]
    return f"<{uri}> " + " ;\n".join(lines) + " ."


def _insert(graph: str, triples: str) -> str:
    return f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{triples}\n}} }}"


def _delete_subject(graph: str, uri: str) -> str:
    return f"DELETE WHERE {{ GRAPH <{graph}> {{ <{uri}> ?p ?o }} }}"


def _delete_versions(graph: str, artifact_id: str) -> str:
    """om:/rdf: 前缀自声明（fuseki.update 不补前缀，漏声明 Jena 解析 400）"""
    return (
        "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
        f"PREFIX om: <{OM_NAMESPACE}>\n"
        f"DELETE {{ GRAPH <{graph}> {{ ?v ?p ?o }} }}\n"
        f"WHERE {{ GRAPH <{graph}> {{\n"
        f"  ?v rdf:type om:OntologyArtifactVersion ;\n"
        f'     om:artifactId "{artifact_id}" .\n'
        f"  ?v ?p ?o .\n"
        f"}} }}"
    )


def _artifact_item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"]["value"],
        "name": row["name"]["value"] if "name" in row else None,
        "artifactType": row["artifactType"]["value"],
        "format": row["format"]["value"],
        "version": int(row["version"]["value"]),
        "content": row["content"]["value"] if "content" in row else None,
        "updatedAt": row["updatedAt"]["value"],
    }


def _version_item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "artifactId": row["artifactId"]["value"],
        "version": int(row["version"]["value"]),
        "format": row["format"]["value"],
        "content": row["content"]["value"] if "content" in row else None,
        "updatedAt": row["updatedAt"]["value"],
    }


class OntologyArtifactService:
    """本体文件库：工件 CRUD + 版本历史 + 下载 on 工作区图"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    def _graph(self) -> str:
        return current_workspace_graph()

    async def _fetch_artifact(self, graph: str, artifact_id: str) -> dict[str, Any]:
        """单工件全量行（含 sourceContent）；不存在抛 404"""
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?id ?name ?artifactType ?format ?version ?updatedAt ?content\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:OntologyArtifact ;\n"
            f'       om:artifactId "{artifact_id}" ;\n'
            "       om:artifactType ?artifactType ;\n"
            "       om:format ?format ;\n"
            "       om:version ?version ;\n"
            "       om:updatedAt ?updatedAt ;\n"
            "       om:sourceContent ?content .\n"
            "  OPTIONAL { ?res om:name ?name }\n"
            "}}"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        if not rows:
            raise EntityNotFoundError(f"本体工件不存在: {artifact_id}")
        return rows[0]

    async def _fetch_version(self, graph: str, artifact_id: str, version: int) -> dict[str, Any]:
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?artifactId ?format ?version ?updatedAt ?content\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:OntologyArtifactVersion ;\n"
            f'       om:artifactId "{artifact_id}" ;\n'
            f"       om:version {int(version)} ;\n"
            "       om:format ?format ;\n"
            "       om:updatedAt ?updatedAt ;\n"
            "       om:sourceContent ?content .\n"
            "}}"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        if not rows:
            raise EntityNotFoundError(f"工件版本不存在: {artifact_id} v{version}")
        return rows[0]

    async def list_artifacts(self) -> list[dict[str, Any]]:
        graph = self._graph()
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?id ?name ?artifactType ?format ?version ?updatedAt\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:OntologyArtifact ;\n"
            "       om:artifactId ?id ;\n"
            "       om:artifactType ?artifactType ;\n"
            "       om:format ?format ;\n"
            "       om:version ?version ;\n"
            "       om:updatedAt ?updatedAt .\n"
            "  OPTIONAL { ?res om:name ?name }\n"
            "}}\n"
            "ORDER BY DESC(?updatedAt)"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        return [_artifact_item(row) for row in rows]

    async def create_artifact(self, payload: dict[str, Any]) -> dict[str, Any]:
        graph = self._graph()
        artifact_id = str(uuid.uuid4())
        name = _optional_text(payload.get("name"))
        artifact_type = _require_text(payload.get("artifactType") or "ONTOLOGY", "artifactType")
        fmt = _require_format(payload.get("format"))
        content = _require_text(payload.get("content"), "content")
        updated_at = _now_iso()
        uri = RESOURCE_BASE + artifact_id
        triples = _artifact_triples(uri, artifact_id, name, artifact_type, fmt, 1, content, updated_at)
        await self._fuseki().update(_insert(graph, triples))
        await self._parse_into_content_graph(graph, artifact_id, fmt, content, rollback=(graph, uri))
        return {
            "id": artifact_id,
            "name": name,
            "artifactType": artifact_type,
            "format": fmt,
            "version": 1,
            "content": content,
            "updatedAt": updated_at,
        }

    async def get_artifact(self, artifact_id: str) -> dict[str, Any]:
        _validate_id(artifact_id)
        return _artifact_item(await self._fetch_artifact(self._graph(), artifact_id))

    async def update_artifact(self, artifact_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        _validate_id(artifact_id)
        graph = self._graph()
        row = await self._fetch_artifact(graph, artifact_id)
        current_version = int(row["version"]["value"])
        expected = payload.get("expectedVersion")
        if expected != current_version:
            raise EntityConflictError(
                f"版本冲突：当前 v{current_version}，请求基于 v{expected}"
            )
        name = _optional_text(payload.get("name")) or (
            row["name"]["value"] if "name" in row else None
        )
        artifact_type = _require_text(payload.get("artifactType") or "ONTOLOGY", "artifactType")
        fmt = _require_format(payload.get("format"))
        content = _require_text(payload.get("content"), "content")
        uri = RESOURCE_BASE + artifact_id
        snapshot_uri = f"{uri}/version/{current_version}"
        snapshot = _version_triples(
            snapshot_uri,
            artifact_id,
            row["format"]["value"],
            current_version,
            row["content"]["value"],
            row["updatedAt"]["value"],
        )
        await self._fuseki().update(_insert(graph, snapshot))
        await self._parse_into_content_graph(
            graph, artifact_id, fmt, content, rollback=(graph, snapshot_uri)
        )
        new_version = current_version + 1
        updated_at = _now_iso()
        await self._fuseki().update(_delete_subject(graph, uri))
        triples = _artifact_triples(
            uri, artifact_id, name, artifact_type, fmt, new_version, content, updated_at
        )
        await self._fuseki().update(_insert(graph, triples))
        return {
            "id": artifact_id,
            "name": name,
            "artifactType": artifact_type,
            "format": fmt,
            "version": new_version,
            "content": content,
            "updatedAt": updated_at,
        }

    async def _parse_into_content_graph(
        self,
        graph: str,
        artifact_id: str,
        fmt: str,
        content: str,
        rollback: tuple[str, str],
    ) -> None:
        """GSP PUT 服务端解析入内容图（整图替换语义天然适配重传）；失败回滚已写行"""
        try:
            await self._fuseki().put_graph(
                _artifact_graph(graph, artifact_id), content, _MEDIA_TYPES[fmt]
            )
        except httpx.HTTPError:
            rollback_graph, rollback_uri = rollback
            await self._fuseki().update(_delete_subject(rollback_graph, rollback_uri))
            raise EntityValidationError(f"content 不是合法的 {fmt} 格式 RDF") from None

    async def delete_artifact(self, artifact_id: str) -> None:
        _validate_id(artifact_id)
        graph = self._graph()
        await self._fetch_artifact(graph, artifact_id)
        fuseki = self._fuseki()
        uri = RESOURCE_BASE + artifact_id
        await fuseki.update(_delete_subject(graph, uri))
        await fuseki.update(_delete_versions(graph, artifact_id))
        await fuseki.delete_graph(_artifact_graph(graph, artifact_id))

    async def list_history(self, artifact_id: str) -> list[dict[str, Any]]:
        _validate_id(artifact_id)
        graph = self._graph()
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?artifactId ?format ?version ?updatedAt\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:OntologyArtifactVersion ;\n"
            f'       om:artifactId "{artifact_id}" ;\n'
            "       om:format ?format ;\n"
            "       om:version ?version ;\n"
            "       om:updatedAt ?updatedAt .\n"
            "}}\n"
            "ORDER BY DESC(?version)"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        return [_version_item(row) for row in rows]

    async def get_version(self, artifact_id: str, version: int) -> dict[str, Any]:
        _validate_id(artifact_id)
        return _version_item(await self._fetch_version(self._graph(), artifact_id, version))

    async def download_artifact(self, artifact_id: str, version: int | None = None) -> dict[str, Any]:
        _validate_id(artifact_id)
        graph = self._graph()
        artifact = _artifact_item(await self._fetch_artifact(graph, artifact_id))
        if version is None:
            fmt, content = artifact["format"], artifact["content"]
        else:
            vrow = _version_item(await self._fetch_version(graph, artifact_id, version))
            fmt, content = vrow["format"], vrow["content"]
        file_name = f"{artifact['name'] or artifact_id}.{_EXTENSIONS[fmt]}"
        return {"fileName": file_name, "mediaType": _MEDIA_TYPES[fmt], "content": content}


ontology_artifact_service = OntologyArtifactService()
