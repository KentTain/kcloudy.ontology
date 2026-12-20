"""本体共享库服务（双中心批 F，fork OntologySharedLibraryService）

纯 Fuseki SPARQL 图复制：release publish 成功后注册共享条目（快照图三元组
复制到 entry 图 + 元数据三元组写共享图），import 将 entry 图复制进目标应用
工作区图并幂等登记 importedBy。同 entryId 对同工作区重复导入跳过。
"""

import uuid
from typing import Any

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.model_service import _escape
from ontology.services.workspace.graph_naming import (
    SHARED_LIBRARY_GRAPH,
    shared_entry_graph,
    workspace_graph,
)

_SHARED_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    "PREFIX om: <https://kcloudy.ai/ontology/>\n"
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
)
ENTRY_KIND = "SHARED_ONTOLOGY"


class OntologySharedLibraryService:
    """共享发布条目：注册（publish 钩子）/列表/幂等导入"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    async def register(
        self,
        tenant_id: str,
        application: str,
        release_id: str,
        version: str,
        notes: str,
        snapshot_graph_uri: str,
    ) -> dict[str, Any]:
        """publish 成功后调用：复制快照图 → entry 图 + 元数据写共享图"""
        entry_id = str(uuid.uuid4())
        entry_graph = shared_entry_graph(entry_id)
        entry_uri = f"{SHARED_LIBRARY_GRAPH}/entry/{entry_id}"
        fuseki = self._fuseki()
        triple_count = await self._count(snapshot_graph_uri)
        await fuseki.update(
            f"{_SHARED_PREFIXES}INSERT {{ GRAPH <{entry_graph}> {{ ?s ?p ?o }} }} "
            f"WHERE {{ GRAPH <{snapshot_graph_uri}> {{ ?s ?p ?o }} }}"
        )
        meta = (
            f"{_SHARED_PREFIXES}INSERT DATA {{ GRAPH <{SHARED_LIBRARY_GRAPH}> {{\n"
            f"  <{entry_uri}> om:workspaceKind \"{ENTRY_KIND}\" ;\n"
            f'    om:entryId "{_escape(entry_id)}" ;\n'
            f'    om:sourceApplication "{_escape(application)}" ;\n'
            f'    om:sourceTenant "{_escape(tenant_id)}" ;\n'
            f'    om:sourceRelease "{_escape(release_id)}" ;\n'
            f'    om:sourceVersion "{_escape(version)}" ;\n'
            f'    om:notes "{_escape(notes or "")}" ;\n'
            f"    om:tripleCount {int(triple_count)} ;\n"
            '    om:importedBy "" .\n'
            "} }"
        )
        await fuseki.update(meta)
        return {
            "entryId": entry_id,
            "sourceApplication": application,
            "version": version,
            "tripleCount": triple_count,
        }

    async def list_entries(
        self, limit: int = 100, tenant_id: str | None = None
    ) -> list[dict[str, Any]]:
        sparql = (
            f"{_SHARED_PREFIXES}"
            "SELECT ?entryId ?sourceTenant ?sourceApplication ?sourceVersion ?notes ?tripleCount ?importedBy\n"
            "WHERE {\n"
            f"  GRAPH <{SHARED_LIBRARY_GRAPH}> {{\n"
            f'    ?res om:workspaceKind "{ENTRY_KIND}" ;\n'
            "         om:entryId ?entryId ;\n"
            "         om:sourceApplication ?sourceApplication ;\n"
            "         om:sourceVersion ?sourceVersion ;\n"
            "         om:tripleCount ?tripleCount .\n"
            "    OPTIONAL { ?res om:sourceTenant ?sourceTenant }\n"
            "    OPTIONAL { ?res om:notes ?notes }\n"
            "    OPTIONAL { ?res om:importedBy ?importedBy }\n"
            "  }\n"
            + (f'    FILTER(?sourceTenant = "{_escape(tenant_id)}")\n' if tenant_id else "")
            + "}\n"
            f"ORDER BY DESC(?tripleCount)\nLIMIT {int(limit)}"
        )
        rows = await self._query_rows(sparql)
        entries: dict[str, dict[str, Any]] = {}
        for row in rows:
            entry_id = row["entryId"]["value"]
            item = entries.get(entry_id)
            if item is None:
                item = {
                    "entryId": entry_id,
                    "sourceApplication": row["sourceApplication"]["value"],
                    "sourceTenant": row["sourceTenant"]["value"] if row.get("sourceTenant") else None,
                    "version": row["sourceVersion"]["value"],
                    "notes": row["notes"]["value"] if row.get("notes") else None,
                    "tripleCount": int(row["tripleCount"]["value"]),
                    "importedBy": [],
                }
                entries[entry_id] = item
            imported = row.get("importedBy")
            if imported and imported["value"]:
                # 多应用导入以多次元数据行表达（register 时 importedBy 单值占位，
                # import 逐应用追加独立行）
                item["importedBy"].append(imported["value"])
        return list(entries.values())

    async def visible_entry_ids(self, tenant_id: str, limit: int = 100) -> list[str]:
        """租户可见共享条目 id 列表（sourceTenant 过滤，图投影/跨图查询共用来源集合）"""
        sparql = (
            f"{_SHARED_PREFIXES}"
            "SELECT ?entryId\n"
            "WHERE {\n"
            f"  GRAPH <{SHARED_LIBRARY_GRAPH}> {{\n"
            f'    ?res om:workspaceKind "{ENTRY_KIND}" ;\n'
            "         om:entryId ?entryId ;\n"
            f'         om:sourceTenant "{_escape(tenant_id)}" ;\n'
            "         om:tripleCount ?tripleCount .\n"
            "  }\n"
            "}\n"
            f"ORDER BY DESC(?tripleCount)\nLIMIT {int(limit)}"
        )
        rows = await self._query_rows(sparql)
        return [row["entryId"]["value"] for row in rows]

    async def import_into(self, tenant_id: str, application: str, entry_id: str) -> dict[str, Any]:
        """复制导入：entry 图 → 目标工作区图 + importedBy 幂等登记"""
        entry_graph = shared_entry_graph(entry_id)
        target_graph = workspace_graph(tenant_id, application)
        fuseki = self._fuseki()
        entry_meta = await self._get_entry(entry_id)
        if entry_meta is None:
            raise EntityNotFoundError(f"共享条目不存在: {entry_id}")
        marker = f"{application}@{entry_id}"
        if marker in entry_meta["importedBy"] or application in entry_meta["importedBy"]:
            return {
                "entryId": entry_id,
                "application": application,
                "imported": False,
                "reason": "ALREADY_IMPORTED",
            }
        await fuseki.update(
            f"{_SHARED_PREFIXES}INSERT {{ GRAPH <{target_graph}> {{ ?s ?p ?o }} }} "
            f"WHERE {{ GRAPH <{entry_graph}> {{ ?s ?p ?o }} }}"
        )
        # importedBy 登记（共享图全局无租户段——共享语义，写独立标注行）
        entry_uri = f"{SHARED_LIBRARY_GRAPH}/entry/{entry_id}"
        await fuseki.update(
            f"{_SHARED_PREFIXES}INSERT DATA {{ GRAPH <{SHARED_LIBRARY_GRAPH}> {{\n"
            f"  <{entry_uri}> om:importedBy \"{_escape(application)}\" .\n"
            "} }"
        )
        return {
            "entryId": entry_id,
            "application": application,
            "imported": True,
            "tripleCount": entry_meta["tripleCount"],
        }

    # ---------- 内部 ----------

    async def _get_entry(self, entry_id: str) -> dict[str, Any] | None:
        from framework.tenant.context import TenantContext

        entries = await self.list_entries(limit=1000, tenant_id=TenantContext.get_tenant_id() or "")
        for entry in entries:
            if entry["entryId"] == entry_id:
                return entry
        return None

    async def _count(self, graph: str) -> int:
        sparql = (
            f"{_SHARED_PREFIXES}"
            "SELECT (COUNT(*) AS ?count) WHERE { GRAPH <" + graph + "> { ?s ?p ?o } }"
        )
        rows = await self._query_rows(sparql)
        return int(rows[0]["count"]["value"]) if rows else 0

    async def _query_rows(self, sparql: str) -> list[dict[str, Any]]:
        data = await self._fuseki().query(sparql)
        return list(data.get("results", {}).get("bindings", []))


ontology_shared_library_service = OntologySharedLibraryService()
