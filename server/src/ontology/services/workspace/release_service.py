"""版本发布流服务（T20，对齐 fork OntologyReleaseService）

发布元数据与事件行写工作区主图；快照复制到独立命名图
`{workspaceGraph}/release/{releaseId}`（不可变）；生产图
`{workspaceGraph}/published` 在 publish/rollback 时整图替换。
状态机 SNAPSHOT → APPROVED → PUBLISHED（rollback 任意态置 ROLLED_BACK），
approve 须 reviewer（fork 同律），publish 仅 APPROVED 可发（409）。

发布门禁（T21 对齐 fork validateSnapshot）：快照 turtle → RDF/OWL 结构
校验（invalid 拒发）→ SHACL 校验（共享形状图，not conforms 拒发）。
fork publish 附带注册共享库（OntologySharedLibraryService，#11 未移植）跳过。

Jena 6.2 拆请求约束同工作区域其余服务；diff 的 FILTER 置于 GRAPH 块外
（fork 实证：Fuseki 不套用嵌在 GRAPH 作用域内的过滤器）。
"""

import uuid
from datetime import datetime, timezone
from typing import Any


from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.compliance_service import validate_rdf
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import current_workspace_graph
from ontology.services.workspace.model_service import (
    OM_NAMESPACE,
    RESOURCE_BASE,
    _require_text,
    _validate_id,
    workspace_graph,
)
from ontology.services.workspace.model_service import _escape as _escape_text
from ontology.services.workspace.shacl_service import ontology_shacl_service

_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    f"PREFIX om: <https://kcloudy.ai/ontology/>\n"
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _release_graph(graph: str, release_id: str) -> str:
    return f"{graph}/release/{release_id}"


def _published_graph(graph: str) -> str:
    return f"{graph}/published"


def _release_uri(release_id: str) -> str:
    return RESOURCE_BASE + release_id


def _release_triples(uri: str, release_id: str, version: str, notes: str | None) -> str:
    lines = [
        "rdf:type om:OntologyRelease",
        'om:workspaceKind "RELEASE"',
        f'om:workspaceId "{release_id}"',
        f'om:releaseVersion "{_escape_text(version)}"',
        'om:status "SNAPSHOT"',
        f'om:createdAt "{_now_iso()}"',
    ]
    if notes:
        lines.append(f'om:notes "{_escape_text(notes)}"')
    return f"<{uri}> " + " ;\n".join(lines) + " ."


def _event_triples(
    uri: str, release_id: str, action: str, actor: str | None, comment: str | None
) -> str:
    lines = [
        "rdf:type om:OntologyReleaseEvent",
        f'om:releaseEventKind "{action}"',
        f'om:releaseId "{release_id}"',
        f'om:eventAt "{_now_iso()}"',
    ]
    if actor:
        lines.append(f'om:actor "{_escape_text(actor)}"')
    if comment:
        lines.append(f'om:comment "{_escape_text(comment)}"')
    return f"<{uri}> " + " ;\n".join(lines) + " ."


def _insert(graph: str, triples: str) -> str:
    return f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{triples}\n}} }}"


def _delete_subject(graph: str, uri: str) -> str:
    return f"DELETE WHERE {{ GRAPH <{graph}> {{ <{uri}> ?p ?o }} }}"


def _copy_workspace_into(graph: str, snapshot: str) -> str:
    """主图→快照图整图复制（排除 RELEASE/EVENT/SHACL_VALIDATION 三族元数据行）；
    FILTER 在 GRAPH 块外。om: 前缀自声明（调用方不拼 _PREFIXES）"""
    return (
        f"PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
        f"PREFIX om: <{OM_NAMESPACE}>\n"
        f"INSERT {{ GRAPH <{snapshot}> {{ ?s ?p ?o }} }}\n"
        f"WHERE {{ GRAPH <{graph}> {{ ?s ?p ?o }}\n"
        "  FILTER NOT EXISTS { ?s rdf:type om:OntologyRelease }\n"
        "  FILTER NOT EXISTS { ?s rdf:type om:OntologyReleaseEvent }\n"
        "  FILTER NOT EXISTS { ?s rdf:type om:ShaclValidationReport } }"
    )


def _copy_graph_into(source: str, target: str) -> str:
    return f"INSERT {{ GRAPH <{target}> {{ ?s ?p ?o }} }} WHERE {{ GRAPH <{source}> {{ ?s ?p ?o }} }}"


def _delete_events(graph: str, release_id: str) -> str:
    """om:/rdf: 前缀自声明（调用方不拼 _PREFIXES）——漏声明 Jena 解析 400"""
    return (
        "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
        f"PREFIX om: <{OM_NAMESPACE}>\n"
        f"DELETE {{ GRAPH <{graph}> {{ ?v ?p ?o }} }}\n"
        f"WHERE {{ GRAPH <{graph}> {{\n"
        "  ?v rdf:type om:OntologyReleaseEvent ;\n"
        f'     om:releaseId "{release_id}" .\n'
        f"  ?v ?p ?o .\n"
        f"}} }}"
    )


def _optional_text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _release_row_item(row: dict[str, Any], triple_count: int | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": row["id"]["value"],
        "version": row["version"]["value"],
        "status": row["status"]["value"] if "status" in row else None,
        "createdAt": row["createdAt"]["value"] if "createdAt" in row else None,
        "notes": row["notes"]["value"] if "notes" in row else None,
        "reviewer": row["reviewer"]["value"] if "reviewer" in row else None,
        "reviewedAt": row["reviewedAt"]["value"] if "reviewedAt" in row else None,
    }
    if triple_count is not None:
        item["tripleCount"] = triple_count
    return item


class OntologyReleaseService:
    """版本发布流：快照→approve→publish→rollback + diff + 下载 on 工作区图"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    def _graph(self) -> str:
        return current_workspace_graph()

    async def _fetch_release(self, graph: str, release_id: str) -> dict[str, Any]:
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?id ?version ?status ?createdAt ?notes ?reviewer ?reviewedAt\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:OntologyRelease ;\n"
            f'       om:workspaceId "{release_id}" ;\n'
            "       om:releaseVersion ?version ;\n"
            "       om:status ?status ;\n"
            "       om:createdAt ?createdAt .\n"
            "  OPTIONAL { ?res om:notes ?notes }\n"
            "  OPTIONAL { ?res om:reviewer ?reviewer }\n"
            "  OPTIONAL { ?res om:reviewedAt ?reviewedAt }\n"
            "  BIND(STR(?res) AS ?id)\n"
            "}}"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        if not rows:
            raise EntityNotFoundError(f"版本快照不存在: {release_id}")
        row = rows[0]
        row["id"] = {"value": release_id}
        return row

    async def _triple_count(self, graph_uri: str) -> int:
        sparql = f"SELECT (COUNT(*) AS ?count) WHERE {{ GRAPH <{graph_uri}> {{ ?s ?p ?o }} }}"
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        return int(rows[0]["count"]["value"]) if rows else 0

    async def _validate_snapshot(self, graph: str, release_id: str) -> dict[str, Any]:
        """发布门禁（fork validateSnapshot）：RDF/OWL 结构校验 → SHACL 校验
        （形状走共享形状图）；任一不过 400 拒绝"""
        snapshot = _release_graph(graph, release_id)
        content = await self._fuseki().query_raw(
            f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{snapshot}> {{ ?s ?p ?o }} }}",
            "text/turtle",
        )
        if not content.strip():
            raise EntityValidationError("快照图为空，无法通过发布校验")
        rdf_report = validate_rdf(content, "TURTLE")
        if not rdf_report["valid"]:
            raise EntityValidationError(
                "RDF_VALIDATION_FAILED: 快照包含非法 RDF/OWL 内容: "
                + str(rdf_report["errors"][0]["message"])
            )
        shacl_report = await ontology_shacl_service.validate(
            {"content": content, "format": "TURTLE"}
        )
        if not shacl_report["conforms"]:
            raise EntityValidationError(
                f"SHACL_VALIDATION_FAILED: 快照未通过 SHACL 校验，"
                f"{shacl_report['violations']} 条违规"
            )
        return {"rdf": rdf_report, "shacl": shacl_report}

    async def _replace_release_into_published(self, graph: str, release_id: str) -> str:
        """生产图整图替换为快照图（DROP 后整图 INSERT；两请求拆分非原子）"""
        snapshot = _release_graph(graph, release_id)
        published = _published_graph(graph)
        await self._fuseki().delete_graph(published)
        await self._fuseki().update(_copy_graph_into(snapshot, published))
        return published

    async def _set_status(
        self,
        graph: str,
        release_id: str,
        status: str,
        timestamp_prop: str,
    ) -> None:
        uri = _release_uri(release_id)
        await self._fuseki().update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{uri}> om:status ?old }} }}"
        )
        await self._fuseki().update(
            f"{_PREFIXES}"
            f"INSERT DATA {{ GRAPH <{graph}> {{\n"
            f'<{uri}> om:status "{status}" ;\n'
            f'om:{timestamp_prop} "{_now_iso()}" .\n'
            "}}"
        )

    async def _replace_literal(self, graph: str, release_id: str, prop: str, value: str) -> None:
        uri = _release_uri(release_id)
        await self._fuseki().update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{uri}> om:{prop} ?old }} }}"
        )
        await self._fuseki().update(
            f"{_PREFIXES}"
            f"INSERT DATA {{ GRAPH <{graph}> {{ <{uri}> om:{prop} \"{_escape_text(value)}\" }} }}"
        )

    async def _record_event(
        self, graph: str, release_id: str, action: str, actor: str | None, comment: str | None
    ) -> None:
        event_uri = f"{_release_uri(release_id)}/event/{uuid.uuid4()}"
        await self._fuseki().update(
            _insert(graph, _event_triples(event_uri, release_id, action, actor, comment))
        )

    async def list_releases(self, limit: int = 100) -> list[dict[str, Any]]:
        graph = self._graph()
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?res ?version ?status ?createdAt ?notes\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:OntologyRelease ;\n"
            "       om:releaseVersion ?version ;\n"
            "       om:status ?status ;\n"
            "       om:createdAt ?createdAt .\n"
            "  OPTIONAL { ?res om:notes ?notes }\n"
            "}}\n"
            "ORDER BY DESC(?createdAt)\n"
            f"LIMIT {int(limit)}"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        result = []
        for row in rows:
            release_id = row["res"]["value"].rsplit("/", 1)[-1]
            row["id"] = {"value": release_id}
            result.append(
                _release_row_item(row, await self._triple_count(_release_graph(graph, release_id)))
            )
        return result

    async def create_release(self, payload: dict[str, Any]) -> dict[str, Any]:
        graph = self._graph()
        version = _require_text(payload.get("version"), "version")
        notes = _optional_text(payload.get("notes"))
        release_id = str(uuid.uuid4())
        snapshot = _release_graph(graph, release_id)
        fuseki = self._fuseki()
        await fuseki.update(_copy_workspace_into(graph, snapshot))
        artifact_ids = (
            await fuseki.query(
                f"{_PREFIXES}"
                "SELECT ?id WHERE { GRAPH <" + graph + "> { ?res om:artifactId ?id } }"
            )
        )["results"]["bindings"]
        for row in artifact_ids:
            source = f"{graph}/artifact/{row['id']['value']}"
            await fuseki.update(_copy_graph_into(source, snapshot))
        await fuseki.update(
            _insert(graph, _release_triples(_release_uri(release_id), release_id, version, notes))
        )
        return await self.get_release(release_id)

    async def get_release(self, release_id: str) -> dict[str, Any]:
        _validate_id(release_id)
        graph = self._graph()
        row = await self._fetch_release(graph, release_id)
        item = _release_row_item(row)
        item["snapshotGraph"] = _release_graph(graph, release_id)
        item["tripleCount"] = await self._triple_count(_release_graph(graph, release_id))
        item["mutable"] = False
        item["history"] = await self.list_history(release_id)
        return item

    async def download_release(self, release_id: str) -> dict[str, Any]:
        _validate_id(release_id)
        graph = self._graph()
        row = await self._fetch_release(graph, release_id)
        snapshot = _release_graph(graph, release_id)
        content = await self._fuseki().query_raw(
            f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{snapshot}> {{ ?s ?p ?o }} }}",
            "text/turtle",
        )
        version = row["version"]["value"]
        return {
            "releaseId": release_id,
            "version": version,
            "status": row["status"]["value"],
            "format": "TURTLE",
            "mediaType": "text/turtle",
            "fileName": f"ontology-release-v{version}-{release_id}.ttl",
            "content": content,
        }

    async def delete_release(self, release_id: str) -> None:
        _validate_id(release_id)
        graph = self._graph()
        await self._fetch_release(graph, release_id)
        fuseki = self._fuseki()
        await fuseki.update(_delete_subject(graph, _release_uri(release_id)))
        await fuseki.update(_delete_events(graph, release_id))
        await fuseki.delete_graph(_release_graph(graph, release_id))

    async def approve_release(self, release_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        _validate_id(release_id)
        graph = self._graph()
        await self._fetch_release(graph, release_id)
        reviewer = _require_text(payload.get("reviewer"), "reviewer")
        comment = _optional_text(payload.get("comment"))
        await self._set_status(graph, release_id, "APPROVED", "reviewedAt")
        await self._replace_literal(graph, release_id, "reviewer", reviewer)
        if comment:
            await self._replace_literal(graph, release_id, "reviewComment", comment)
        await self._record_event(graph, release_id, "APPROVED", reviewer, comment)
        return await self.get_release(release_id)

    async def validate_release(self, release_id: str) -> dict[str, Any]:
        _validate_id(release_id)
        graph = self._graph()
        row = await self._fetch_release(graph, release_id)
        validation = await self._validate_snapshot(graph, release_id)
        item = _release_row_item(row)
        item["validation"] = validation
        item["validated"] = True
        return item

    async def publish_release(self, release_id: str) -> dict[str, Any]:
        _validate_id(release_id)
        graph = self._graph()
        row = await self._fetch_release(graph, release_id)
        if row["status"]["value"] != "APPROVED":
            raise EntityConflictError(
                f"仅 APPROVED 状态可发布，当前状态: {row['status']['value']}"
            )
        validation = await self._validate_snapshot(graph, release_id)
        published = await self._replace_release_into_published(graph, release_id)
        await self._set_status(graph, release_id, "PUBLISHED", "publishedAt")
        await self._record_event(graph, release_id, "PUBLISHED", "system", None)
        # 双中心批 F：发布成功后注册共享库条目（独立副本；失败不回滚发布，
        # 登记于 item["sharedLibrary"] 的错误信息）
        shared_registration: dict[str, Any] | None = None
        try:
            from framework.tenant.context import TenantContext

            from ontology.services.workspace.shared_library_service import ontology_shared_library_service

            shared_registration = await ontology_shared_library_service.register(
                tenant_id=TenantContext.get_tenant_id() or "",
                application=graph.rsplit("/", 1)[-1],
                release_id=release_id,
                version=str(row.get("version", {}).get("value", "")),
                notes=str(row.get("notes", {}).get("value", "")) if row.get("notes") else "",
                snapshot_graph_uri=_release_graph(graph, release_id),
            )
        except Exception as exc:  # noqa: BLE001 共享注册失败不阻断发布
            shared_registration = {"error": f"{type(exc).__name__}: {exc}"[:500]}
        item = _release_row_item(row)
        item["status"] = "PUBLISHED"
        item["publishedGraph"] = published
        item["published"] = True
        item["validation"] = validation
        item["sharedLibrary"] = shared_registration
        return item

    async def rollback_release(self, release_id: str) -> dict[str, Any]:
        _validate_id(release_id)
        graph = self._graph()
        row = await self._fetch_release(graph, release_id)
        validation = await self._validate_snapshot(graph, release_id)
        published = await self._replace_release_into_published(graph, release_id)
        await self._set_status(graph, release_id, "ROLLED_BACK", "rolledBackAt")
        await self._record_event(graph, release_id, "ROLLED_BACK", "system", None)
        item = _release_row_item(row)
        item["status"] = "ROLLED_BACK"
        item["publishedGraph"] = published
        item["rolledBack"] = True
        item["validation"] = validation
        item["history"] = await self.list_history(release_id)
        return item

    async def diff_release(self, release_id: str, limit: int = 200) -> dict[str, Any]:
        _validate_id(release_id)
        graph = self._graph()
        await self._fetch_release(graph, release_id)
        snapshot = _release_graph(graph, release_id)
        added_query = (
            f"{_PREFIXES}"
            "SELECT ?s ?p ?o WHERE { GRAPH <" + graph + "> { ?s ?p ?o }\n"
            "  FILTER NOT EXISTS { ?s rdf:type om:OntologyRelease }\n"
            "  FILTER NOT EXISTS { ?s rdf:type om:OntologyReleaseEvent }\n"
            "  FILTER NOT EXISTS { ?s rdf:type om:ShaclValidationReport }\n"
            f"  FILTER NOT EXISTS {{ GRAPH <{snapshot}> {{ ?s ?p ?o }} }} }}\n"
            f"LIMIT {int(limit)}"
        )
        removed_query = (
            "SELECT ?s ?p ?o WHERE { GRAPH <" + snapshot + "> { ?s ?p ?o }\n"
            f"  FILTER NOT EXISTS {{ GRAPH <{graph}> {{ ?s ?p ?o }} }} }}\n"
            f"LIMIT {int(limit)}"
        )
        added = (await self._fuseki().query(added_query))["results"]["bindings"]
        removed = (await self._fuseki().query(removed_query))["results"]["bindings"]
        return {
            "releaseId": release_id,
            "added": added,
            "removed": removed,
            "addedReturned": len(added),
            "removedReturned": len(removed),
            "truncated": len(added) == limit or len(removed) == limit,
        }

    async def list_history(self, release_id: str) -> list[dict[str, Any]]:
        graph = self._graph()
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?action ?actor ?at ?comment\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?event rdf:type om:OntologyReleaseEvent ;\n"
            "         om:releaseEventKind ?action ;\n"
            f'         om:releaseId "{release_id}" ;\n'
            "         om:eventAt ?at .\n"
            "  OPTIONAL { ?event om:actor ?actor }\n"
            "  OPTIONAL { ?event om:comment ?comment }\n"
            "}}\n"
            "ORDER BY ASC(?at)"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        return [
            {
                "action": row["action"]["value"],
                "actor": row["actor"]["value"] if "actor" in row else None,
                "at": row["at"]["value"],
                "comment": row["comment"]["value"] if "comment" in row else None,
            }
            for row in rows
        ]


ontology_release_service = OntologyReleaseService()
