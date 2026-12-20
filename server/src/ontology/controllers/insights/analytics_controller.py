"""Web 使用分析端点（C7 D5/D7/D8）

采集登录态即可（浏览即采集，不设权限码，事件归属从令牌解析）；
查询面 `ontology:asset:read` + 读审计。
"""

from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from framework.permission.audit_writer import write_audit
from framework.tenant.context import TenantContext
from iam.dependencies import get_current_user_id, require_permission
from ontology.services.insights import analytics_service
from ontology.services.insights.analytics_service import (
    AnalyticsValidationError,
    UnknownReportTypeError,
)

router = APIRouter()


@router.post("/analytics/web/events/collect")
async def collect_events(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    tenant_id = TenantContext.get_tenant_id()
    if not tenant_id:
        raise HTTPException(status_code=401, detail="缺少租户上下文")
    try:
        return await analytics_service.collect_events(
            session, tenant_id=tenant_id, user_id=user_id, events=body.get("events")
        )
    except AnalyticsValidationError as error:
        raise HTTPException(status_code=400, detail={"errors": error.errors}) from error


@router.get("/analytics/dataInsights/data/{reportDataType}/{dataDate}")
async def get_daily_report(
    reportDataType: str,
    dataDate: date,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    try:
        report_type = analytics_service.require_report_type(reportDataType)
    except UnknownReportTypeError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    result = await analytics_service.get_daily_report(session, report_type, dataDate)
    await write_audit(
        session=session,
        business_domain="ontology",
        operation_type="read",
        resource_type="web_analytics_report",
        resource_name=f"{reportDataType}/{dataDate.isoformat()}",
    )
    return result


@router.get("/analytics/dataInsights/data/{reportDataType}")
async def list_reports(
    reportDataType: str,
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:asset:read")),
):
    try:
        report_type = analytics_service.require_report_type(reportDataType)
    except UnknownReportTypeError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    result = await analytics_service.list_reports(
        session, report_type, limit=limit, offset=offset
    )
    await write_audit(
        session=session,
        business_domain="ontology",
        operation_type="read",
        resource_type="web_analytics_report",
        resource_name=reportDataType,
    )
    return result
