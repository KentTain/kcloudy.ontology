"""数据面 payload 内嵌端点（design.md D1 内嵌三分法）

joins/customMetric/columns/dataModel/pipelineObservability/inspectionQuery 六组
子资源路由（tasks 2.1-2.6），全部经 data_plane_service 走 repository.update_entity
（版本随写递增），禁止绕过引擎直改 payload。

挂载次序约束：本控制器必须先于实体工厂路由注册（module.get_routers 次序），
工厂贪婪 GET /name/{fqn:path} 会吞掉 /name/{fqn}/columns 等子路径。
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.ctx import get_user_id
from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityNotFoundError
from ontology.common.paging import build_paging
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.entities import ASSET_SPECS, TEST_CASE_SPEC
from ontology.services.entity.data_plane_service import data_plane_service
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import (
    _materialize_column_fqns,
    entity_to_om_dict,
)

router = APIRouter()

_table_repository = EntityRepository(ASSET_SPECS["table"])
_test_case_repository = EntityRepository(TEST_CASE_SPEC)


async def _require_table(session: AsyncSession, table_id: str):
    return await _table_repository.require_by_id(session, table_id)


def _om(entity) -> dict:
    return entity_to_om_dict(entity)


# ------------------------------------------------------------------
# 2.3 columns：全量列表 + 列搜索（先声明 by-name 路由）
# ------------------------------------------------------------------


def _table_columns(entity) -> list[dict]:
    columns = list((entity.payload or {}).get("columns", []))
    # 列级 FQN 读时物化（OM 契约），与 entity_to_om_dict 表详情出口同源；
    # 缺失时前端按 name 兜底拼 PUT /columns/name 400（缺所属表前缀）
    holder = {"fullyQualifiedName": entity.fully_qualified_name, "columns": columns}
    _materialize_column_fqns(entity, holder)
    return holder["columns"]


@router.get("/tables/name/{fqn:path}/columns", response_class=ORJSONResponse)
async def list_table_columns_by_name(
    fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _resolve_table_by_fqn(session, fqn))
    return _table_columns(entity)


@router.get("/tables/{table_id}/columns", response_class=ORJSONResponse)
async def list_table_columns(
    table_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _require_table(session, table_id))
    return _table_columns(entity)


@router.get("/tables/name/{fqn:path}/columns/search", response_class=ORJSONResponse)
async def search_table_columns_by_name(
    fqn: str,
    keyword: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _resolve_table_by_fqn(session, fqn))
    items, total = data_plane_service.search_columns(
        _table_columns(entity), keyword, limit, offset
    )
    return {"data": items, "paging": build_paging(offset=offset, limit=limit, total=total)}


@router.get("/tables/{table_id}/columns/search", response_class=ORJSONResponse)
async def search_table_columns(
    table_id: str,
    keyword: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _require_table(session, table_id))
    items, total = data_plane_service.search_columns(
        _table_columns(entity), keyword, limit, offset
    )
    return {"data": items, "paging": build_paging(offset=offset, limit=limit, total=total)}


async def _resolve_table_by_fqn(session: AsyncSession, fqn: str):
    entity = await _table_repository.get_by_fqn(session, fqn)
    if entity is None:
        raise EntityNotFoundError(f"table 不存在: {fqn}")
    return entity


@router.put("/columns/name/{fqn:path}", response_class=ORJSONResponse)
async def update_column_by_name(
    fqn: str,
    body: dict = Body(...),
    entity_type: str = Query("table", alias="entityType"),
    session: AsyncSession = Depends(get_db_session),
):
    """列编辑（Alon DatabaseTableColumnEditDialog 消费）：列内嵌表 payload.columns，
    剥 FQN 末段定位所属表后合并更新可编辑字段（版本随表实体写递增）"""
    if entity_type != "table":
        raise HTTPException(status_code=400, detail=f"仅支持 table 列编辑: {entity_type}")
    table_fqn, sep, _column_name = fqn.rpartition(".")
    if not sep or not table_fqn:
        raise HTTPException(status_code=400, detail=f"列 FQN 缺所属表前缀: {fqn}")
    entity = await _run(lambda: _resolve_table_by_fqn(session, table_fqn))
    return await _run(
        lambda: data_plane_service.update_column(
            session, _table_repository, entity, fqn, body, user_id=get_user_id()
        )
    )


# ------------------------------------------------------------------
# 2.1 joins（OM PutJoin：整体替换该表 joins 记录）
# ------------------------------------------------------------------


@router.put("/tables/{table_id}/joins", response_class=ORJSONResponse)
async def set_table_joins(
    table_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(
        lambda: data_plane_service.set_joins(session, _table_repository, table_id, body)
    )
    return _om(entity)


# ------------------------------------------------------------------
# 2.2 customMetric（表级 columnName=None；列级带 columnName）
# ------------------------------------------------------------------


@router.put("/tables/{table_id}/customMetric", response_class=ORJSONResponse)
async def upsert_table_custom_metric(
    table_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    if not body.get("name"):
        raise HTTPException(status_code=400, detail="customMetric name 为必填字段")
    entity = await _run(
        lambda: data_plane_service.upsert_custom_metric(
            session, _table_repository, table_id, body
        )
    )
    return _om(entity)


@router.delete(
    "/tables/{table_id}/customMetric/{column_name}/{custom_metric_name}",
    response_class=ORJSONResponse,
)
async def delete_column_custom_metric(
    table_id: str,
    column_name: str,
    custom_metric_name: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(
        lambda: data_plane_service.delete_custom_metric(
            session, _table_repository, table_id, custom_metric_name, column_name
        )
    )
    return _om(entity)


@router.delete(
    "/tables/{table_id}/customMetric/{custom_metric_name}",
    response_class=ORJSONResponse,
)
async def delete_table_custom_metric(
    table_id: str,
    custom_metric_name: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(
        lambda: data_plane_service.delete_custom_metric(
            session, _table_repository, table_id, custom_metric_name
        )
    )
    return _om(entity)


# ------------------------------------------------------------------
# 2.4 dataModel（整体挂载/替换；C4 引用校验归一化）
# ------------------------------------------------------------------


async def _resolve_dashboard_data_model(session: AsyncSession, body: dict) -> dict:
    """dashboardDataModel 引用校验（id/fqn，存在且同租户，否则 404）并归一化"""
    from ontology.common.exceptions import EntityNotFoundError
    from ontology.entities import ASSET_V2_SPECS
    from ontology.services.entity.entity_repository import EntityRepository

    repository = EntityRepository(ASSET_V2_SPECS["dashboardDataModel"])
    entity = None
    if body.get("id"):
        entity = await repository.get_by_id(session, str(body["id"]))
    if entity is None and body.get("fullyQualifiedName"):
        entity = await repository.get_by_fqn(session, str(body["fullyQualifiedName"]))
    if entity is None:
        raise EntityNotFoundError(
            f"dashboardDataModel 不存在: {body.get('id') or body.get('fullyQualifiedName')}"
        )
    return {
        "id": str(entity.id),
        "type": "dashboardDataModel",
        "fullyQualifiedName": entity.fully_qualified_name,
    }


@router.put("/tables/{table_id}/dataModel", response_class=ORJSONResponse)
async def set_table_data_model(
    table_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    reference = await _run(lambda: _resolve_dashboard_data_model(session, body))
    entity = await _run(
        lambda: data_plane_service.set_data_model(
            session, _table_repository, table_id, reference
        )
    )
    return _om(entity)


# ------------------------------------------------------------------
# 2.5 pipelineObservability（列表字段，按 pipelineFqn 增删）
# ------------------------------------------------------------------


@router.get(
    "/tables/name/{fqn:path}/pipelineObservability", response_class=ORJSONResponse
)
async def get_table_pipeline_observability_by_name(
    fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _resolve_table_by_fqn(session, fqn))
    return await _run(
        lambda: data_plane_service.get_pipeline_observability(
            session, _table_repository, entity.id
        )
    )


@router.get("/tables/{table_id}/pipelineObservability", response_class=ORJSONResponse)
async def get_table_pipeline_observability(
    table_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: data_plane_service.get_pipeline_observability(
            session, _table_repository, table_id
        )
    )


@router.put("/tables/{table_id}/pipelineObservability", response_class=ORJSONResponse)
async def put_table_pipeline_observability(
    table_id: str,
    entries: list[dict] = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: data_plane_service.put_pipeline_observability(
            session, _table_repository, table_id, entries
        )
    )


@router.put(
    "/tables/{table_id}/pipelineObservability/{pipeline_fqn}",
    response_class=ORJSONResponse,
)
async def upsert_table_pipeline_observability_entry(
    table_id: str,
    pipeline_fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: data_plane_service.upsert_pipeline_observability_entry(
            session, _table_repository, table_id, pipeline_fqn, body
        )
    )


@router.delete(
    "/tables/{table_id}/pipelineObservability/{pipeline_fqn}",
    response_class=ORJSONResponse,
)
async def delete_table_pipeline_observability_entry(
    table_id: str,
    pipeline_fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: data_plane_service.delete_pipeline_observability(
            session, _table_repository, table_id, pipeline_fqn
        )
    )


@router.delete("/tables/{table_id}/pipelineObservability", response_class=ORJSONResponse)
async def delete_table_pipeline_observability(
    table_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: data_plane_service.delete_pipeline_observability(
            session, _table_repository, table_id
        )
    )


# ------------------------------------------------------------------
# 2.6 inspectionQuery（testCase 检查查询，整体设置）
# ------------------------------------------------------------------


@router.put("/testCases/{test_case_id}/inspectionQuery", response_class=ORJSONResponse)
async def set_test_case_inspection_query(
    test_case_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(
        lambda: data_plane_service.set_inspection_query(
            session, _test_case_repository, test_case_id, body
        )
    )
    return _om(entity)
