"""dataContract 契约面控制器（C8：按实体读取/search/数据产品挂接/结果/草稿校验）

OM 2.x DataContractResource 形态适配：无检索集群时 search 走 ILIKE 过滤；
results 读时聚合不落库（design D2），PUT 写 payload.latestResult；validate
双端点共用草稿校验（design D3，400 逐项错误）。
挂载次序约束：须先于 dataContracts 实体工厂（GET /{id} 会吞 /entity、/search）。
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from iam.dependencies import require_permission
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.paging import build_paging
from ontology.services.contract.contract_service import contract_service
from ontology.services.entity.entity_serializer import entity_to_om_dict

router = APIRouter()


@router.get("/dataContracts/entity", response_class=ORJSONResponse)
async def get_contracts_by_entity(
    session: AsyncSession = Depends(get_db_session),
    entity_fqn: str | None = Query(None, alias="entityFQN"),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
):
    if not entity_fqn:
        raise HTTPException(status_code=400, detail="entityFQN 为必填参数")
    entities, total = await contract_service.list_by_entity(
        session, entity_fqn, limit=limit, offset=offset
    )
    return {
        "data": [entity_to_om_dict(entity) for entity in entities],
        "paging": build_paging(offset=offset, limit=limit, total=total),
    }


@router.get("/dataContracts/search", response_class=ORJSONResponse)
async def search_contracts(
    session: AsyncSession = Depends(get_db_session),
    q: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
):
    entities, total = await contract_service.search(
        session, q or "", limit=limit, offset=offset
    )
    return {
        "data": [entity_to_om_dict(entity) for entity in entities],
        "paging": build_paging(offset=offset, limit=limit, total=total),
    }


@router.get("/dataProducts/{product_id}/dataContract", response_class=ORJSONResponse)
async def get_product_contract(
    product_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
):
    contract = await contract_service.contract_for_data_product(session, product_id)
    return entity_to_om_dict(contract)


@router.get("/dataContracts/{contract_id}/results", response_class=ORJSONResponse)
async def list_contract_results(
    contract_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
):
    contract = await contract_service.repository.require_by_id(session, contract_id)
    summary = await contract_service.aggregate_results(session, contract)
    if summary is None:
        return {"data": [], "paging": build_paging(offset=0, limit=10, total=0)}
    return {"data": [summary], "paging": build_paging(offset=0, limit=10, total=1)}


@router.put("/dataContracts/{contract_id}/results", response_class=ORJSONResponse)
async def put_contract_result(
    contract_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:datacontract:write")),
):
    contract = await contract_service.put_result(session, contract_id, body)
    return entity_to_om_dict(contract)


def _validation_response(errors: list[str]) -> ORJSONResponse:
    return ORJSONResponse(
        status_code=400,
        content={"code": 400, "message": "契约草稿校验失败", "errors": errors},
    )


@router.post("/dataContracts/entity/validate", response_class=ORJSONResponse)
async def validate_contract_draft(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
):
    errors = await contract_service.validate_draft(session, body)
    if errors:
        return _validation_response(errors)
    return {"valid": True, "errors": []}


@router.post("/dataContracts/{contract_id}/validate", response_class=ORJSONResponse)
async def validate_contract(
    contract_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
):
    contract = await contract_service.repository.require_by_id(session, contract_id)
    errors = await contract_service.validate_draft(session, contract.payload or {})
    if errors:
        return _validation_response(errors)
    return {"valid": True, "errors": []}
