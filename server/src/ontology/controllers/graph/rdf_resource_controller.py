"""RDF 资源面端点（OM 2.0.7 五组缺口补齐）

- GET /rdf/entity/{entityType}/{entityId}：实体 RDF 序列化（graph:read）
- GET/POST /rdf/sparql：只读 SPARQL（graph:read；写动词 400 拒入；
  inference 枚举校验）
- POST /rdf/sparql/update：写 SPARQL（graph:write；审计留痕）
- GET /rdf/inference/lineage/{entityId}：推理血缘投影（graph:read）
- GET /rdf/debug/glossary-relations：术语关系诊断（graph:read）
- GET /rdf/sparql/graphs：数据集图探测（unionDefaultGraph/命名图清单，
  graph:read）

挂载次序：/rdf 字面前缀，与工厂 /{collection}/{ref} 无贪婪交集；
先于工厂挂载（与既有 rdf_ontology_controller 并列）。
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse, PlainTextResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import require_permission
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.graph.rdf_resource_service import rdf_resource_service

router = APIRouter()


@router.get("/rdf/entity/{entity_type}/{entity_id}")
async def rdf_entity(
    entity_type: str,
    entity_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:graph:read")),
    format: str = Query("turtle"),
):
    media_type, text = await _run(lambda: 
        rdf_resource_service.serialize_entity(session, entity_type, entity_id, format)
    )
    return Response(content=text, media_type=f"{media_type}; charset=utf-8")


@router.get("/rdf/sparql", response_class=ORJSONResponse)
async def rdf_sparql_get(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:graph:read")),
    query: str = Query(...),
    format: str = Query("json"),
    inference: str = Query("none"),
):
    result = await _run(lambda: rdf_resource_service.execute_read(query, fmt=format, inference=inference))
    if isinstance(result, str):
        return PlainTextResponse(result, media_type="text/plain; charset=utf-8")
    return ORJSONResponse(result)


@router.post("/rdf/sparql", response_class=ORJSONResponse)
async def rdf_sparql_post(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:graph:read")),
    query: str = Body(..., media_type="application/sparql-query"),
    format: str = Query("json"),
    inference: str = Query("none"),
):
    result = await _run(lambda: rdf_resource_service.execute_read(query, fmt=format, inference=inference))
    if isinstance(result, str):
        return PlainTextResponse(result, media_type="text/plain; charset=utf-8")
    return ORJSONResponse(result)


@router.post("/rdf/sparql/update", response_class=ORJSONResponse)
async def rdf_sparql_update(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:graph:write")),
    update: str = Body(..., media_type="application/sparql-update"),
):
    return await _run(lambda: rdf_resource_service.execute_update(update))


@router.get("/rdf/sparql/graphs", response_class=ORJSONResponse)
async def rdf_sparql_graphs(
    _perm: None = Depends(require_permission("ontology:graph:read")),
):
    return await _run(lambda: rdf_resource_service.probe_dataset_graphs())


@router.get("/rdf/inference/lineage/{entity_id}", response_class=ORJSONResponse)
async def rdf_inference_lineage(
    entity_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:graph:read")),
    direction: str = Query("both", pattern="^(in|out|both)$"),
    depth: int = Query(3, ge=1, le=10),
):
    return await _run(lambda: 
        rdf_resource_service.lineage_projection(
            session, entity_id, direction=direction, depth=depth
        )
    )


@router.get("/rdf/debug/glossary-relations", response_class=ORJSONResponse)
async def rdf_debug_glossary_relations(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:graph:read")),
):
    return await _run(lambda: rdf_resource_service.glossary_relations_debug(session))
