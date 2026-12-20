"""质量定义端点（用例执行触发：postgres 内置执行器 + 其余类型 vendor runner，design D7）"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.response import ApiResponse
from framework.database.dependencies import get_db_session
from framework.ingestion.errors import MissingDependencyError, WorkflowConfigError
from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.quality import quality_execution_service as qes
from ontology.services.quality import quality_vendor_runner as qvr
from ontology.services.entity.feature_flags import require_flag

router = APIRouter()

EXECUTION_PLANE_NOTE = {
    "semantic": "execution-plane",
    "note": "postgres 直连源库执行 validator（内置）；其余类型 vendor TestSuiteWorkflow 进程内执行",
}


@router.post("/testCases/{entity_id}/execute")
async def execute_test_case(
    entity_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    """执行用例：按源库服务类型分派（postgres 内置 / 其余 vendor），结果走副作用链"""
    await _run(lambda: require_flag(session, "quality_enabled"))
    try:
        target = await qvr.resolve_execution_target(session, entity_id)
        if target.service_type == "postgres":
            result = await qes.execute_test_case(session, entity_id)
        else:
            await qvr.ensure_suite_linkage(session, target)
            # vendor sink 经 HTTP 回读目录（套件引用/用例清单），前置装配先落库
            await session.commit()
            from framework.clients.metadata_ingestion_client import (
                get_metadata_ingestion_client,
            )

            result = await get_metadata_ingestion_client().run_test_suite_workflow(
                table_fqn=target.table_fqn,
                service_payload=dict(target.service.payload or {}),
                connector=target.service_type,
            )
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except (MissingDependencyError, WorkflowConfigError, ValueError) as error:
        # 依赖缺失/配置缺项（PAT 未配置）均为 400 + 指引，不裸抛 5xx
        raise HTTPException(status_code=400, detail=str(error)) from error
    await session.commit()
    return ApiResponse.success(data={**result, **EXECUTION_PLANE_NOTE})
