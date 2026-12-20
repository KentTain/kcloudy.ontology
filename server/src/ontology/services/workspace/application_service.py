"""本体应用服务（双中心改造批 A3）

应用是本体中心工作区的业务边界：CRUD + 默认应用惰性物化（存量工作区数据
归属，同术语关系类型注册表惰性物化先例）+ 级联删除（清空工作区三图）+
应用级图投影（fork alon applications/{name}/graph，建模页数据源）。

scope 语义：workspace 仅工作区图；application（默认）工作区+引用闭包可达的
共享词表节点；all 工作区+全部租户共享条目类/属性。节点带 source 标记，
共享实例不投影（对齐 alon OntologyGraphService.project）；mode=model 类+属性、
mode=data 类+实例。
"""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.models import (
    APPLICATION_CONFIG_KEYS,
    APPLICATION_ICON_CONFIG_KEYS,
    APPLICATION_NAME_PATTERN,
    OmOntologyApplication,
)
from ontology.schemas.workspace.application import (
    OntologyApplicationConfig,
    OntologyApplicationResponse,
)
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import (
    DEFAULT_APPLICATION,
    inferred_graph,
    production_graph,
    shared_entry_graph,
    workspace_graph,
)
from ontology.services.workspace.shared_library_service import ontology_shared_library_service

DEFAULT_APPLICATION_DISPLAY_NAME = "默认本体应用"
SOURCE_ROW_LIMIT = 5000  # 共享来源单类目行上限（超限置 sourceTruncated）
_GRAPH_SCOPES = ("workspace", "application", "all")


def _require_tenant() -> str:
    tenant_id = TenantContext.get_tenant_id()
    if not tenant_id:
        raise TenantContextMissingError("本体应用要求租户上下文")
    return tenant_id


def _row_to_response(row: OmOntologyApplication) -> dict[str, Any]:
    config = dict(row.config or {})
    return OntologyApplicationResponse(
        id=row.id,
        name=row.name,
        displayName=row.display_name,
        description=row.description,
        config=OntologyApplicationConfig(
            productDomains=list(config.get("productDomains") or []),
            metadataSources=list(config.get("metadataSources") or []),
            linkedGlossaries=list(config.get("linkedGlossaries") or []),
            iconKey=config.get("iconKey"),
            iconFileId=config.get("iconFileId"),
        ),
        createdAt=row.created_at.isoformat() if row.created_at else None,
        updatedAt=row.updated_at.isoformat() if row.updated_at else None,
    ).model_dump()


class OntologyApplicationService:
    """本体应用 CRUD 与工作区边界管理"""

    async def list_applications(
        self,
        session: AsyncSession,
        limit: int = 100,
        offset: int = 0,
        search: str | None = None,
    ) -> dict[str, Any]:
        tenant_id = _require_tenant()
        stmt = select(OmOntologyApplication).where(OmOntologyApplication.tenant_id == tenant_id)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                OmOntologyApplication.name.ilike(pattern)
                | OmOntologyApplication.display_name.ilike(pattern)
            )
        total = await session.scalar(
            select(func.count()).select_from(stmt.order_by(None).subquery())
        )
        rows = (
            (await session.execute(stmt.order_by(OmOntologyApplication.created_at).offset(offset).limit(limit)))
            .scalars()
            .all()
        )
        return {
            "data": [_row_to_response(row) for row in rows],
            "paging": {"total": int(total or 0), "limit": limit, "offset": offset},
        }

    async def get_application_row(self, session: AsyncSession, name: str) -> OmOntologyApplication:
        tenant_id = _require_tenant()
        row = (
            await session.execute(
                select(OmOntologyApplication).where(
                    OmOntologyApplication.tenant_id == tenant_id,
                    OmOntologyApplication.name == name,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise EntityNotFoundError(f"本体应用不存在: {name}")
        return row

    async def get_application(self, session: AsyncSession, name: str) -> dict[str, Any]:
        return _row_to_response(await self.get_application_row(session, name))

    async def get_or_create_default(self, session: AsyncSession, user_id: str | None = None) -> OmOntologyApplication:
        """默认应用惰性物化（存量全局工作区数据归属）"""
        try:
            return await self.get_application_row(session, DEFAULT_APPLICATION)
        except EntityNotFoundError:
            row = OmOntologyApplication(
                id=str(uuid.uuid4()),
                tenant_id=_require_tenant(),
                name=DEFAULT_APPLICATION,
                display_name=DEFAULT_APPLICATION_DISPLAY_NAME,
                description="存量工作区数据归属的默认应用（首次访问自动创建）",
                config={},
            )
            if user_id:
                row.created_by = user_id
            session.add(row)
            await session.flush()
            return row

    async def create_application(
        self, session: AsyncSession, data: dict[str, Any], user_id: str
    ) -> dict[str, Any]:
        name = (data.get("name") or "").strip()
        if not APPLICATION_NAME_PATTERN.match(name):
            raise EntityValidationError("应用标识须为字母开头的 3-64 位字母/数字/下划线")
        tenant_id = _require_tenant()
        exists = (
            await session.execute(
                select(OmOntologyApplication.id).where(
                    OmOntologyApplication.tenant_id == tenant_id,
                    OmOntologyApplication.name == name,
                )
            )
        ).scalar_one_or_none()
        if exists:
            raise EntityConflictError(f"应用标识已存在: {name}")
        row = OmOntologyApplication(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            name=name,
            display_name=(data.get("displayName") or "").strip() or None,
            description=(data.get("description") or "").strip() or None,
            config=self._normalize_config(data.get("config")),
        )
        row.created_by = user_id
        row.updated_by = user_id
        session.add(row)
        await session.flush()
        return _row_to_response(row)

    async def update_application(
        self, session: AsyncSession, name: str, data: dict[str, Any], user_id: str
    ) -> dict[str, Any]:
        row = await self.get_application_row(session, name)
        if "displayName" in data:
            row.display_name = (data.get("displayName") or "").strip() or None
        if "description" in data:
            row.description = (data.get("description") or "").strip() or None
        row.updated_by = user_id
        await session.flush()
        await session.refresh(row)  # flush 后审计列部分过期，延迟加载会越 greenlet 边界
        return _row_to_response(row)

    async def update_config(
        self, session: AsyncSession, name: str, config: dict[str, Any], user_id: str
    ) -> dict[str, Any]:
        row = await self.get_application_row(session, name)
        row.config = self._normalize_config(config)
        row.updated_by = user_id
        await session.flush()
        await session.refresh(row)  # flush 后审计列部分过期，延迟加载会越 greenlet 边界
        return _row_to_response(row)

    async def delete_application(self, session: AsyncSession, name: str, user_id: str) -> dict[str, str]:
        """级联删除：清空工作区三图（主图/推理物化图/生产图）后删应用行

        默认应用禁止删除（存量数据归属边界）；快照图（release 级）随发布域
        清理钩子处置（批 F），残留影响有限并登记于实施记录。
        """
        if name == DEFAULT_APPLICATION:
            raise EntityValidationError("默认应用不可删除")
        row = await self.get_application_row(session, name)
        tenant_id = row.tenant_id
        fuseki = self._fuseki()
        for graph in (
            workspace_graph(tenant_id, name),
            inferred_graph(tenant_id, name),
            production_graph(tenant_id, name),
        ):
            await fuseki.delete_graph(graph)
        await session.delete(row)
        await session.flush()
        return {"deleted": name}

    async def application_graph(
        self,
        session: AsyncSession,
        name: str,
        scope: str = "application",
        mode: str = "model",
        limit: int = 1000,
    ) -> dict[str, Any]:
        """应用级图投影（建模页/详情页数据源，fork alon graph 端点形态）

        scope=workspace 仅工作区；application 工作区+引用闭包可达的共享节点；
        all 工作区+全部租户共享条目类/属性。共享实例不投影（对齐 alon）。
        """
        if scope not in _GRAPH_SCOPES:
            raise EntityValidationError(f"scope 不支持: {scope}（workspace/application/all）")
        if mode not in ("model", "data"):
            raise EntityValidationError(f"mode 不支持: {mode}（model/data）")
        await self.get_application_row(session, name)
        tenant_id = _require_tenant()
        fuseki = self._fuseki()
        ws_graph = workspace_graph(tenant_id, name)

        shared_graphs: list[str] = []
        if scope != "workspace":
            entry_ids = await ontology_shared_library_service.visible_entry_ids(tenant_id)
            shared_graphs = [shared_entry_graph(entry_id) for entry_id in entry_ids]

        nodes: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, Any]] = []
        references: dict[str, list[str]] = {}
        truncated = False
        source_truncated = False

        ws_sources = {ws_graph: "workspace"}
        ws_counts = {kind: await self._kind_count(fuseki, [ws_graph], kind) for kind in ("CLASS", "PROPERTY", "INDIVIDUAL")}
        if (
            ws_counts["CLASS"] > limit
            or ws_counts["PROPERTY" if mode == "model" else "INDIVIDUAL"] > limit
        ):
            truncated = True

        def take(group: list[dict[str, Any]], kind: str) -> None:
            for row in group:
                uri = row["uri"]
                if uri in nodes:
                    # 工作区与共享条目 URI 冲突时以工作区节点为准（导入副本同 URI）
                    continue
                nodes[uri] = self._node(row, kind)
                for parent in row.get("parents") or ():
                    references.setdefault(uri, []).append(parent)
                    if kind == "CLASS":
                        edges.append({"source": uri, "target": parent, "relation": "subClassOf"})
                for domain in row.get("domains") or ():
                    references.setdefault(uri, []).append(domain)
                    if kind == "PROPERTY":
                        edges.append({"source": domain, "target": uri, "relation": "domain"})
                for rng in row.get("ranges") or ():
                    references.setdefault(uri, []).append(rng)
                    if kind == "PROPERTY":
                        edges.append({"source": uri, "target": rng, "relation": "range"})
                for cls in row.get("classes") or ():
                    references.setdefault(uri, []).append(cls)
                    if kind == "INDIVIDUAL":
                        edges.append({"source": uri, "target": cls, "relation": "instanceOf"})

        take(await self._kind_rows(fuseki, [ws_graph], "CLASS", limit * 4, ws_sources), "CLASS")
        if mode == "model":
            take(await self._kind_rows(fuseki, [ws_graph], "PROPERTY", limit * 4, ws_sources), "PROPERTY")
        else:
            take(await self._kind_rows(fuseki, [ws_graph], "INDIVIDUAL", limit * 4, ws_sources), "INDIVIDUAL")

        if shared_graphs:
            shared_sources = {graph: "shared" for graph in shared_graphs}
            shared_class_count = await self._kind_count(fuseki, shared_graphs, "CLASS")
            if shared_class_count > SOURCE_ROW_LIMIT:
                source_truncated = True
            take(
                await self._kind_rows(fuseki, shared_graphs, "CLASS", SOURCE_ROW_LIMIT * 4, shared_sources),
                "CLASS",
            )
            shared_prop_count = await self._kind_count(fuseki, shared_graphs, "PROPERTY")
            if shared_prop_count > SOURCE_ROW_LIMIT:
                source_truncated = True
            take(
                await self._kind_rows(fuseki, shared_graphs, "PROPERTY", SOURCE_ROW_LIMIT * 4, shared_sources),
                "PROPERTY",
            )

        known = set(nodes)
        selected = {uri for uri, node in nodes.items() if node["source"] == "workspace"}
        if scope == "all":
            selected = set(known)
        elif scope == "application":
            stack = list(selected)
            while stack:
                uri = stack.pop()
                for ref in references.get(uri, ()):
                    if ref in known and ref not in selected:
                        selected.add(ref)
                        stack.append(ref)

        unresolved: list[dict[str, str]] = []
        omitted: list[str] = []
        reported: set[str] = set()
        for uri in selected:
            for ref in references.get(uri, ()):
                if ref in selected or ref in reported:
                    continue
                reported.add(ref)
                if ref in known:
                    omitted.append(ref)
                else:
                    unresolved.append(
                        {"uri": ref, "status": "notChecked" if source_truncated else "outsideAvailableVocabulary"}
                    )

        edges = [edge for edge in edges if edge["source"] in selected]
        projected = [nodes[uri] for uri in selected]
        if len(projected) > limit:
            projected = projected[:limit]
            truncated = True

        stats = {
            "classes": ws_counts["CLASS"],
            "properties": ws_counts["PROPERTY"],
            "individuals": ws_counts["INDIVIDUAL"],
            "nodes": len(projected),
            "edges": len(edges),
        }
        return {
            "application": name,
            "scope": scope,
            "mode": mode,
            "graph": {"nodes": projected, "edges": edges, "stats": stats},
            "unresolvedReferences": unresolved,
            "omittedReferences": omitted,
            "truncated": truncated,
            "sourceTruncated": source_truncated,
            "countsExact": not source_truncated,
        }

    # ---------- 内部 ----------

    def _fuseki(self) -> FusekiClient:
        return get_fuseki_client()

    @staticmethod
    def _normalize_config(value: Any) -> dict[str, Any]:
        config_raw = value if isinstance(value, dict) else {}
        normalized: dict[str, Any] = {}
        for key in APPLICATION_CONFIG_KEYS:
            items = config_raw.get(key) or []
            if not isinstance(items, list):
                raise EntityValidationError(f"config.{key} 须为字符串数组")
            normalized[key] = [str(v).strip() for v in items if str(v).strip()]
        # 图标两键为字符串单值（设计 §1.1）：str 或 None 放行，其余类型 400
        for key in APPLICATION_ICON_CONFIG_KEYS:
            if key not in config_raw:
                continue
            item = config_raw.get(key)
            if item is None:
                normalized[key] = None
            elif isinstance(item, str):
                stripped = item.strip()
                normalized[key] = stripped or None
            else:
                raise EntityValidationError(f"config.{key} 须为字符串或 null")
        return normalized

    @staticmethod
    async def _kind_rows(
        fuseki: FusekiClient,
        graphs: list[str],
        kind: str,
        limit: int,
        sources: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        optional = {
            "CLASS": "OPTIONAL { ?res rdfs:subClassOf ?ref }",
            "PROPERTY": (
                "OPTIONAL { ?res rdfs:domain ?ref }\n"
                "    OPTIONAL { ?res rdfs:range ?ref2 }"
            ),
            "INDIVIDUAL": "OPTIONAL { ?res rdf:type ?ref . FILTER(?ref != owl:NamedIndividual) }",
        }
        ref_key_by_position = {
            "CLASS": {"ref": "parents"},
            "PROPERTY": {"ref": "domains", "ref2": "ranges"},
            "INDIVIDUAL": {"ref": "classes"},
        }
        values = "VALUES ?g { " + " ".join(f"<{graph}>" for graph in graphs) + " }"
        source_by_graph = sources or {graph: "workspace" for graph in graphs}
        sparql = (
            "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
            "PREFIX owl: <http://www.w3.org/2002/07/owl#>\n"
            f"PREFIX om: <https://kcloudy.ai/ontology/>\n"
            "SELECT ?g ?res ?id ?name ?label ?ref ?ref2\n"
            "WHERE {\n"
            f"  {values}\n"
            "  GRAPH ?g {\n"
            f'    ?res om:workspaceKind "{kind}" ;\n'
            "         om:workspaceId ?id ;\n"
            "         om:name ?name ;\n"
            "         rdfs:label ?label .\n"
            f"    {optional[kind]}\n"
            "  }\n"
            "}\n"
            f"LIMIT {int(limit)}\n"
        )
        data = await fuseki.query(sparql)
        rows = list(data.get("results", {}).get("bindings", []))
        merged: dict[str, dict[str, Any]] = {}
        ref_keys = ref_key_by_position[kind]
        for row in rows:
            uri = row["res"]["value"]
            item = merged.get(uri)
            if item is None:
                item = {
                    "uri": uri,
                    "id": row["id"]["value"],
                    "name": row["name"]["value"],
                    "label": row["label"]["value"],
                    "source": source_by_graph.get(row["g"]["value"], "workspace"),
                    "parents": [],
                    "domains": [],
                    "ranges": [],
                    "classes": [],
                }
                merged[uri] = item
            for var, key in ref_keys.items():
                ref = row.get(var)
                if ref is not None and ref["value"] not in item[key]:
                    item[key].append(ref["value"])
        return list(merged.values())

    @staticmethod
    async def _kind_count(fuseki: FusekiClient, graphs: list[str], kind: str) -> int:
        values = "VALUES ?g { " + " ".join(f"<{graph}>" for graph in graphs) + " }"
        sparql = (
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
            f"PREFIX om: <https://kcloudy.ai/ontology/>\n"
            "SELECT (COUNT(DISTINCT ?res) AS ?count)\n"
            "WHERE {\n"
            f"  {values}\n"
            f'  GRAPH ?g {{ ?res om:workspaceKind "{kind}" }}\n'
            "}\n"
        )
        data = await fuseki.query(sparql)
        bindings = data.get("results", {}).get("bindings", [])
        if not bindings:
            return 0
        return int(bindings[0]["count"]["value"])

    @staticmethod
    def _node(row: dict[str, Any], kind: str) -> dict[str, Any]:
        return {
            "id": row["id"],
            "uri": row["uri"],
            "kind": kind,
            "name": row["name"],
            "label": row["label"],
            "source": row.get("source", "workspace"),
        }


ontology_application_service = OntologyApplicationService()
