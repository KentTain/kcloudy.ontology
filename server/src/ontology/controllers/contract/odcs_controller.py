"""ODCS 3.1.0 契约导入/导出面控制器（OM 2.0.7 ODCS 端点对齐）

挂载次序约束：须先于 dataContracts 实体工厂（GET /{contract_id} 会吞
/{contract_id}/odcs/yaml 与 odcs/parse/yaml 前缀），module.py 的
data_contract_extra_router 已置于工厂之前。
"""

from fastapi import APIRouter, Body, Depends, Query
from iam.dependencies import require_permission
from fastapi.responses import ORJSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.entity.entity_controller_factory import _ERROR_STATUS, _run
from ontology.services.contract.odcs_service import odcs_service

router = APIRouter()


@router.post("/dataContracts/odcs/parse/yaml", response_class=ORJSONResponse)
async def parse_odcs_yaml(
    body: str = Body(..., media_type="application/yaml"),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
):
    return odcs_service.parse_summary(body)


@router.post("/dataContracts/odcs/yaml", response_class=ORJSONResponse)
async def import_odcs_yaml(
    session: AsyncSession = Depends(get_db_session),
    body: str = Body(..., media_type="application/yaml"),
    entityId: str = Query(...),
    entityType: str = Query("table"),
    objectName: str | None = Query(None),
    createTestCases: bool = Query(True),
    _perm: None = Depends(require_permission("ontology:datacontract:write")),
):
    contract = (await _run(lambda: odcs_service.import_from_yaml(
        session,
        body,
        entity_id=entityId,
        entity_type=entityType,
        object_name=objectName,
        create_test_cases=createTestCases,
    )))
    return _contract_response(contract)


@router.put("/dataContracts/odcs/yaml", response_class=ORJSONResponse)
async def create_or_update_odcs_yaml(
    session: AsyncSession = Depends(get_db_session),
    body: str = Body(..., media_type="application/yaml"),
    entityId: str = Query(...),
    entityType: str = Query("table"),
    objectName: str | None = Query(None),
    mode: str = Query("merge", pattern="^(merge|replace)$"),
    createTestCases: bool = Query(True),
    _perm: None = Depends(require_permission("ontology:datacontract:write")),
):
    contract = (await _run(lambda: odcs_service.create_or_update_from_yaml(
        session,
        body,
        entity_id=entityId,
        entity_type=entityType,
        object_name=objectName,
        mode=mode,
        create_test_cases=createTestCases,
    )))
    return _contract_response(contract)


@router.get("/dataContracts/{contract_id}/odcs/yaml")
async def export_odcs_yaml(
    contract_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:datacontract:read")),
) -> Response:
    content = (await _run(lambda: odcs_service.export_to_yaml(session, contract_id)))
    return Response(content=content, media_type="application/yaml")


def _contract_response(contract) -> dict:
    from ontology.services.entity.entity_serializer import entity_to_om_dict

    return entity_to_om_dict(contract)
