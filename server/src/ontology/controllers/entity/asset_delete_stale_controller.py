"""资产族 deleteStale 控制器（vendor ometa delete_stale_entities 契约面）

vendor 管线 sink 复跑按 DELETE/POST /{assetCollection}/deleteStale 清理
白名单外存量；资产域留守 ontology（MI 底座化批 B6），清理逻辑走本体
硬删除服务。服务族连通测试端点已迁 mi（service_controller）。

覆盖面沿用原 service_controller 映射：DELETE 限 v1 六族分表资产，
POST 限 apiCollections/apiEndpoints（其余集合 404/零清理保真）。
"""

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from framework.entity.controller_factory import _run
from ontology.services.entity.entity_hard_delete_service import (
    delete_stale_entities,
    delete_stale_entities_scoped,
)

router = APIRouter()

# POST 面覆盖集合（v1 分表资产子集；历史映射保真）
_STALE_CLEANUP_COLLECTIONS = ("apiCollections", "apiEndpoints")


def _stale_result(deleted: int) -> dict:
    """BulkOperationResult 响应面（vendor 按 model_validate 回读）"""
    return {
        "dryRun": False,
        "numberOfRowsProcessed": deleted,
        "numberOfRowsPassed": deleted,
        "numberOfRowsFailed": 0,
    }


def _asset_spec_by_collection(collection: str):
    """v1 资产 spec 按集合路径解析（请求期惰性解析，资产声明留守本模块）"""
    from ontology.entities import ASSET_SPECS

    return next(
        (spec for spec in ASSET_SPECS.values() if spec.collection_path == collection),
        None,
    )


@router.delete("/{collection}/deleteStale", response_class=ORJSONResponse)
async def delete_stale_entities_v2(
    collection: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """vendor OM 2.0 契约（metadata.ingestion.api.delete -> ometa
    delete_stale_entities）：DELETE + {scopeFqn/scopeEntityType/seenFqns/
    recursive}；scope 前缀圈定、seenFqns 白名单外软删并级联清理。
    返回面与 BulkOperationResult 对齐（vendor 按 model_validate 回读）"""
    spec = _asset_spec_by_collection(collection)
    if spec is None:
        # 平台未建模的集合（如 storedProcedures）：确无存量行，回零清理成功，
        # 不得 404——vendor 拿到 404 会转 legacy 分页清理并对未知集合再次失败
        return _stale_result(0)
    scope_fqn = str((body or {}).get("scopeFqn") or "")
    seen_fqns = list((body or {}).get("seenFqns") or [])
    if not scope_fqn:
        raise HTTPException(status_code=400, detail="deleteStale 缺少 scopeFqn")
    deleted = await _run(
        lambda: delete_stale_entities_scoped(session, spec, scope_fqn, seen_fqns)
    )
    return _stale_result(deleted)


@router.post("/{collection}/deleteStale", response_class=ORJSONResponse)
async def delete_stale_assets(
    collection: str,
    keep_identifiers: list[str] = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    if collection not in _STALE_CLEANUP_COLLECTIONS:
        raise HTTPException(
            status_code=404, detail=f"集合不支持 deleteStale: {collection}"
        )
    spec = _asset_spec_by_collection(collection)
    deleted = await _run(lambda: delete_stale_entities(session, spec, keep_identifiers))
    return {"deleted": deleted}
