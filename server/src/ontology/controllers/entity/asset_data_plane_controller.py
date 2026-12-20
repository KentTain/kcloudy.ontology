"""资产数据面端点（独立存储类，tasks 3.1-3.3/3.7）

sampleData（om_sample_data）/ profilerConfig（payload 内嵌）/ 画像查询
（om_profile 时序）/ testCase failedRowsSample（复用 om_sample_data）。

挂载次序约束：先于实体工厂路由注册（module.get_routers 次序），
工厂贪婪 GET /name/{fqn:path} 会吞掉本控制器子路径。
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityNotFoundError
from ontology.common.paging import build_paging
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.entities import ASSET_SPECS, ASSET_V2_SPECS, TEST_CASE_SPEC
from ontology.services.entity.data_plane_service import data_plane_service
from ontology.services.entity.data_plane_store import profile_store, sample_data_store
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.quality import test_result_service as test_result_service

router = APIRouter()


def _epoch_to_dt(value: int | None) -> datetime | None:
    return datetime.fromtimestamp(value, tz=timezone.utc) if value is not None else None


def _profile_row(row) -> dict:
    entry = {"profiledAt": row.profiled_at.isoformat(), **(row.metrics or {})}
    if row.column_name is not None:
        entry["columnName"] = row.column_name
    return entry


# ------------------------------------------------------------------
# 3.1 sampleData：Table/Topic/Container/SearchIndex（om_sample_data 整体替换）
# ------------------------------------------------------------------


def _register_sample_data_routes(collection: str, entity_type: str, spec) -> None:
    repository = EntityRepository(spec)

    async def _resolve(session: AsyncSession, entity_id: str):
        return await repository.require_by_id(session, entity_id)

    @router.put(f"/{collection}/{{entity_id}}/sampleData", response_class=ORJSONResponse)
    async def put_sample_data(
        entity_id: str,
        body: dict = Body(...),
        session: AsyncSession = Depends(get_db_session),
    ):
        entity = await _run(lambda: _resolve(session, entity_id))
        await sample_data_store.put(
            session, entity_type, entity.fully_qualified_name, body
        )
        # OM Java addSampleData 返回 table.withSampleData(tableData)：
        # vendor ingest_table_sample_data 以 resp["sampleData"] 解析响应，
        # 裸 body 缺键会触发 KeyError→吞错→sink 假阴性 failed
        return {**entity_to_om_dict(entity), "sampleData": body}

    @router.get(f"/{collection}/{{entity_id}}/sampleData", response_class=ORJSONResponse)
    async def get_sample_data(
        entity_id: str,
        session: AsyncSession = Depends(get_db_session),
    ):
        entity = await _run(lambda: _resolve(session, entity_id))
        record = await sample_data_store.get(
            session, entity_type, entity.fully_qualified_name
        )
        # vendor get_sample_data 以 Table(**resp) 解析完整实体
        return {
            **entity_to_om_dict(entity),
            "sampleData": record.rows if record is not None else {},
        }

    @router.delete(
        f"/{collection}/{{entity_id}}/sampleData", response_class=ORJSONResponse
    )
    async def delete_sample_data(
        entity_id: str,
        session: AsyncSession = Depends(get_db_session),
    ):
        entity = await _run(lambda: _resolve(session, entity_id))
        deleted = await sample_data_store.delete(
            session, entity_type, entity.fully_qualified_name
        )
        if not deleted:
            raise HTTPException(
                status_code=404, detail=f"sampleData 不存在: {entity.fully_qualified_name}"
            )
        return {"deleted": True}


_register_sample_data_routes("tables", "table", ASSET_SPECS["table"])
_register_sample_data_routes("topics", "topic", ASSET_V2_SPECS["topic"])
_register_sample_data_routes("containers", "container", ASSET_V2_SPECS["container"])
_register_sample_data_routes("searchIndexes", "searchIndex", ASSET_V2_SPECS["searchIndex"])


# ------------------------------------------------------------------
# 3.2 profilerConfig：table/tableProfilerConfig + databaseSchema/... （payload 内嵌）
# ------------------------------------------------------------------


def _register_profiler_config_routes(collection: str, section: str, spec) -> None:
    repository = EntityRepository(spec)

    @router.put(f"/{collection}/{{entity_id}}/{section}", response_class=ORJSONResponse)
    async def put_profiler_config(
        entity_id: str,
        body: dict = Body(...),
        session: AsyncSession = Depends(get_db_session),
    ):
        entity = await _run(
            lambda: data_plane_service.set_payload_section(
                session, repository, entity_id, section, body
            )
        )
        return entity_to_om_dict(entity)

    @router.get(f"/{collection}/{{entity_id}}/{section}", response_class=ORJSONResponse)
    async def get_profiler_config(
        entity_id: str,
        session: AsyncSession = Depends(get_db_session),
    ):
        return await _run(
            lambda: data_plane_service.get_payload_section(
                session, repository, entity_id, section
            )
        )

    @router.delete(f"/{collection}/{{entity_id}}/{section}", response_class=ORJSONResponse)
    async def delete_profiler_config(
        entity_id: str,
        session: AsyncSession = Depends(get_db_session),
    ):
        entity = await _run(
            lambda: data_plane_service.clear_payload_section(
                session, repository, entity_id, section
            )
        )
        return entity_to_om_dict(entity)


_register_profiler_config_routes("tables", "tableProfilerConfig", ASSET_SPECS["table"])
_register_profiler_config_routes(
    "databaseSchemas", "databaseSchemaProfilerConfig", ASSET_SPECS["databaseSchema"]
)


# ------------------------------------------------------------------
# 3.3 画像查询：tableProfile/columnProfile/systemProfile（latest + 时间窗）
# ------------------------------------------------------------------


_table_repo = EntityRepository(ASSET_SPECS["table"])


async def _resolve_table(session: AsyncSession, fqn_or_id: str):
    entity = await _table_repo.get_by_fqn(session, fqn_or_id)
    if entity is None:
        entity = await _table_repo.get_by_id(session, fqn_or_id)
    if entity is None:
        raise EntityNotFoundError(f"table 不存在: {fqn_or_id}")
    return entity


# ------------------------------------------------------------------
# 6.1 实体关系图（design D7 FQN 包含链；先于贪婪路由与画像路由注册）
# ------------------------------------------------------------------


@router.get("/tables/entityRelationship", response_class=ORJSONResponse)
async def get_entity_relationship(
    fqn: str = Query(...),
    upstreamDepth: int = Query(3, ge=0, le=3),
    downstreamDepth: int = Query(3, ge=0, le=3),
    includeDeleted: bool = Query(False),
    session: AsyncSession = Depends(get_db_session),
):
    from ontology.services.entity.entity_relationship_service import entity_relationship_graph

    return await _run(
        lambda: entity_relationship_graph(
            session,
            fqn,
            upstream_depth=upstreamDepth,
            downstream_depth=downstreamDepth,
            include_deleted=includeDeleted,
        )
    )


@router.get("/tables/entityRelationship/{direction}", response_class=ORJSONResponse)
async def get_entity_relationship_direction(
    direction: str,
    fqn: str = Query(...),
    upstreamDepth: int = Query(3, ge=0, le=3),
    downstreamDepth: int = Query(3, ge=0, le=3),
    includeDeleted: bool = Query(False),
    session: AsyncSession = Depends(get_db_session),
):
    from ontology.services.entity.entity_relationship_service import entity_relationship_graph

    if direction not in ("Upstream", "Downstream"):
        raise HTTPException(
            status_code=400, detail=f"非法 direction: {direction}（合法值 Upstream/Downstream）"
        )
    return await _run(
        lambda: entity_relationship_graph(
            session,
            fqn,
            upstream_depth=upstreamDepth,
            downstream_depth=downstreamDepth,
            include_deleted=includeDeleted,
            direction=direction,
        )
    )


@router.get("/tables/{fqn}/tableProfile/latest", response_class=ORJSONResponse)
async def get_latest_table_profile(
    fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _resolve_table(session, fqn))
    row = await profile_store.latest(
        session, profile_type="table", fqn=entity.fully_qualified_name
    )
    if row is None:
        raise EntityNotFoundError(f"tableProfile 不存在: {entity.fully_qualified_name}")
    return _profile_row(row)


@router.get("/tables/{fqn}/tableProfile", response_class=ORJSONResponse)
async def list_table_profiles(
    fqn: str,
    start_ts: int | None = Query(None, alias="startTs"),
    end_ts: int | None = Query(None, alias="endTs"),
    limit: int = Query(100, ge=1, le=1000000),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _resolve_table(session, fqn))
    rows = await profile_store.list_window(
        session,
        profile_type="table",
        fqn=entity.fully_qualified_name,
        start=_epoch_to_dt(start_ts),
        end=_epoch_to_dt(end_ts),
        limit=limit,
    )
    return {"data": [_profile_row(r) for r in rows], "paging": build_paging(offset=0, limit=limit, total=len(rows))}


def _ms_to_dt(value: int | None) -> datetime:
    # vendor Timestamp=epoch 毫秒（CreateTableProfileRequest 写面）；读面 startTs/endTs 是秒制勿混用
    if value is None:
        return datetime.now(timezone.utc)
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc)


@router.put("/tables/{entity_id}/tableProfile", response_class=ORJSONResponse)
async def put_table_profile(
    entity_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """ometa ingest_profile_data 写面（vendor PUT {suffix}/{table.id}/tableProfile）。

    CreateTableProfileRequest 三键分解落 om_profile（table/column/system 三类行），
    响应回 OM 表实体 dict 供 ometa `Table(**resp)` 解析。
    """
    entity = await _run(lambda: _resolve_table(session, entity_id))
    fqn = entity.fully_qualified_name
    table_profile = body.get("tableProfile") or {}
    await profile_store.add(
        session,
        profile_type="table",
        fqn=fqn,
        profiled_at=_ms_to_dt(table_profile.get("timestamp")),
        metrics={k: v for k, v in table_profile.items() if k != "timestamp"},
    )
    for column in body.get("columnProfile") or []:
        await profile_store.add(
            session,
            profile_type="column",
            fqn=fqn,
            profiled_at=_ms_to_dt(column.get("timestamp")),
            metrics={k: v for k, v in column.items() if k not in ("timestamp", "name")},
            column_name=column.get("name"),
        )
    for system in body.get("systemProfile") or []:
        await profile_store.add(
            session,
            profile_type="system",
            fqn=fqn,
            profiled_at=_ms_to_dt(system.get("timestamp")),
            metrics={k: v for k, v in system.items() if k != "timestamp"},
        )
    return entity_to_om_dict(entity)


@router.get("/tables/{fqn}/columnProfile", response_class=ORJSONResponse)
async def list_column_profiles(
    fqn: str,
    start_ts: int | None = Query(None, alias="startTs"),
    end_ts: int | None = Query(None, alias="endTs"),
    limit: int = Query(100, ge=1, le=1000000),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _resolve_table(session, fqn))
    rows = await profile_store.list_window(
        session,
        profile_type="column",
        fqn=entity.fully_qualified_name,
        start=_epoch_to_dt(start_ts),
        end=_epoch_to_dt(end_ts),
        limit=limit,
    )
    return {"data": [_profile_row(r) for r in rows], "paging": build_paging(offset=0, limit=limit, total=len(rows))}


@router.get("/tables/{fqn}/systemProfile", response_class=ORJSONResponse)
async def list_system_profiles(
    fqn: str,
    start_ts: int | None = Query(None, alias="startTs"),
    end_ts: int | None = Query(None, alias="endTs"),
    limit: int = Query(100, ge=1, le=1000000),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _resolve_table(session, fqn))
    rows = await profile_store.list_window(
        session,
        profile_type="system",
        fqn=entity.fully_qualified_name,
        start=_epoch_to_dt(start_ts),
        end=_epoch_to_dt(end_ts),
        limit=limit,
    )
    return {"data": [_profile_row(r) for r in rows], "paging": build_paging(offset=0, limit=limit, total=len(rows))}


# ------------------------------------------------------------------
# 3.7 testCase failedRowsSample（复用 om_sample_data，entity_type=testCase）
# ------------------------------------------------------------------


_test_case_repo = EntityRepository(TEST_CASE_SPEC)


@router.put("/testCases/{test_case_id}/failedRowsSample", response_class=ORJSONResponse)
async def put_failed_rows_sample(
    test_case_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _test_case_repo.require_by_id(session, test_case_id))
    # OM Failed 门控：最新结果缺失或非 Failed 时拒绝写入样本
    latest = await test_result_service.latest_result(session, entity.fully_qualified_name)
    if latest is None or latest["status"] != "Failed":
        raise HTTPException(
            status_code=400,
            detail="仅最新结果为 Failed 的用例可写入失败样本（当前无结果或非 Failed）",
        )
    await sample_data_store.put(
        session, "testCase", entity.fully_qualified_name, body
    )
    return body


@router.get("/testCases/{test_case_id}/failedRowsSample", response_class=ORJSONResponse)
async def get_failed_rows_sample(
    test_case_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _test_case_repo.require_by_id(session, test_case_id))
    record = await sample_data_store.get(session, "testCase", entity.fully_qualified_name)
    return record.rows if record is not None else {}


@router.delete("/testCases/{test_case_id}/failedRowsSample", response_class=ORJSONResponse)
async def delete_failed_rows_sample(
    test_case_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(lambda: _test_case_repo.require_by_id(session, test_case_id))
    deleted = await sample_data_store.delete(session, "testCase", entity.fully_qualified_name)
    if not deleted:
        raise HTTPException(
            status_code=404, detail=f"failedRowsSample 不存在: {entity.fully_qualified_name}"
        )
    return {"deleted": True}
