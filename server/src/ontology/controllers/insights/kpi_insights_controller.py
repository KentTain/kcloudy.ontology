"""KPI 与洞察图表域端点（三期 3.1-3.4）

CRUD 14 由实体引擎工厂承载（kpis / insightCharts collection）；本路由承载：
chart aggregate 即席聚合、ReportData 数据端点 4 条、SystemChart 4 条（含 SSE
流）、KPI 结果子资源 2 条。挂载先于 kpis 工厂路由（GET /{entity_id} 吞子路径）。
"""

from datetime import date as date_type
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import ORJSONResponse, StreamingResponse
from sqlalchemy import func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.response import ApiResponse
from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.entities.insights import KPI_SPEC
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.insights import insights_kpi_service as iks

router = APIRouter()

# KPI 单数别名族（前端 kpi.ts/my-data.ts 按 /kpi/{fqn} 寻址结果子资源——
# 实体本体走 /kpi 单数工厂别名，结果按 fqn 解析实体后复用 insights service）
kpi_repository = EntityRepository(KPI_SPEC)


async def _resolve_kpi_id_by_fqn(session: AsyncSession, kpi_fqn: str) -> str:
    entity = await kpi_repository.get_by_fqn(session, kpi_fqn)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"KPI 不存在: {kpi_fqn}")
    return str(entity.id)


def _parse_date(value: str | None, field: str) -> date_type | None:
    if value is None:
        return None
    try:
        return date_type.fromisoformat(value)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=f"{field} 非法日期: {value}") from error


@router.post("/insightCharts/{chart_id}/aggregate")
async def aggregate_chart(
    chart_id: str,
    body: dict | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    """按图表定义维度/度量在报表快照上聚合（越界日期裁剪）"""
    chart = await iks.require_chart(session, chart_id)
    params = body or {}
    date_from = _parse_date(params.get("dateFrom"), "dateFrom")
    date_to = _parse_date(params.get("dateTo"), "dateTo")
    result = await iks.chart_aggregate(
        session, dict(chart.payload or {}), date_from=date_from, date_to=date_to
    )
    return ApiResponse.success(data=result)


@router.post("/reportData/generate")
async def generate_report_data(
    body: dict | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    """手动触发每日快照（与定时任务共用同一幂等函数）"""
    params = body or {}
    data_date = _parse_date(params.get("date"), "date")
    result = await iks.run_daily_snapshot(session, data_date)
    await session.commit()
    return ApiResponse.success(data=result)


@router.get("/reportData/{report_data_type}/{data_date}")
async def get_report_data(
    report_data_type: str,
    data_date: str,
    session: AsyncSession = Depends(get_db_session),
):
    rows = await iks.get_report_data(
        session, report_data_type, date_from=_parse_date(data_date, "data_date"),
        date_to=_parse_date(data_date, "data_date"), limit=1,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="快照不存在")
    return ApiResponse.success(data=rows[0])


@router.get("/reportData/{report_data_type}")
async def list_report_data(
    report_data_type: str,
    dateFrom: str | None = None,
    dateTo: str | None = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_db_session),
):
    rows = await iks.get_report_data(
        session,
        report_data_type,
        date_from=_parse_date(dateFrom, "dateFrom"),
        date_to=_parse_date(dateTo, "dateTo"),
        limit=limit,
    )
    return ApiResponse.success(data=rows)


@router.delete("/reportData/{report_data_type}/{data_date}")
async def delete_report_data(
    report_data_type: str,
    data_date: str,
    session: AsyncSession = Depends(get_db_session),
):
    deleted = await iks.delete_report_data(
        session, report_data_type, _parse_date(data_date, "data_date")
    )
    await session.commit()
    if not deleted:
        raise HTTPException(status_code=404, detail="快照不存在")
    return ApiResponse.success(data={"deleted": True})


@router.get("/systemCharts")
async def list_system_charts(session: AsyncSession = Depends(get_db_session)):
    data = []
    for name in iks.SYSTEM_CHARTS:
        data.append(await iks.system_chart_data(session, name))
    return ApiResponse.success(data=data)


@router.get("/systemCharts/{name}/stream")
async def stream_system_chart(name: str, request: Request):
    """SystemChart SSE 流（租户内指标，断线重连从头读取）"""
    if name not in iks.SYSTEM_CHARTS:
        raise HTTPException(status_code=404, detail=f"系统图表不存在: {name}")
    tenant_id = TenantContext.get_tenant_id()
    return StreamingResponse(
        iks.stream_system_chart(name, tenant_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/systemCharts/{name}")
async def get_system_chart(name: str, session: AsyncSession = Depends(get_db_session)):
    if name not in iks.SYSTEM_CHARTS:
        raise HTTPException(status_code=404, detail=f"系统图表不存在: {name}")
    return ApiResponse.success(data=iks.SYSTEM_CHARTS[name] | {"name": name})


@router.get("/systemCharts/{name}/data")
async def get_system_chart_data(name: str, session: AsyncSession = Depends(get_db_session)):
    data = await iks.system_chart_data(session, name)
    if not data:
        raise HTTPException(status_code=404, detail=f"系统图表不存在: {name}")
    return ApiResponse.success(data=data)


@router.get("/kpis/{kpi_id}/kpiResult")
async def list_kpi_results(
    kpi_id: str,
    limit: int = 50,
    session: AsyncSession = Depends(get_db_session),
):
    if await iks.require_kpi(session, kpi_id) is None:
        raise HTTPException(status_code=404, detail=f"KPI 不存在: {kpi_id}")
    # OM 形状：results 键包结果数组，元素为图表序列点 {day, count, value, ...}
    # （前端 KpiTrendCard/toChartSeries 按 point.day 排序、point.count/value 取值；
    #  评估行形态 {evaluatedAt, value} 会让点解析落空 → 趋势图空态、进度恒 0）
    rows = await iks.list_kpi_results(session, kpi_id, limit=limit)
    # OM 裸形状（前端 OM 客户端不做信封解包——analytics 端点同因先例）
    return ORJSONResponse({"results": [_kpi_result_chart_form(row) for row in rows]})


def _kpi_result_chart_form(row: dict) -> dict:
    """KPI 评估行 → OM 图表序列点：day/timestamp=epoch ms、count/value=当前值

    已带 day 的输入（图表形态）原样透传；评估行形态（evaluatedAt/value）
    转换派生（day=epoch ms、count=value）。
    """
    if row.get("day") is not None:
        return row
    evaluated = row.get("evaluatedAt")
    day = None
    if evaluated:
        try:
            day = int(datetime.fromisoformat(str(evaluated)).timestamp() * 1000)
        except ValueError:
            day = None
    value = row.get("value")
    return {
        "day": day,
        "count": value,
        "value": value,
        "metTarget": row.get("metTarget"),
        "targetValue": row.get("targetValue"),
    }


@router.get("/kpis/{kpi_id}/latestKpiResult")
async def latest_kpi_result(kpi_id: str, session: AsyncSession = Depends(get_db_session)):
    if await iks.require_kpi(session, kpi_id) is None:
        raise HTTPException(status_code=404, detail=f"KPI 不存在: {kpi_id}")
    result = await iks.latest_kpi_result(session, kpi_id)
    # 未产出时返回空而非错误（spec 场景：latestKpiResult 未产出返回空）
    # OM 裸形状评估行透传（前端 getKpiProgress 读 value/targetValue 算进度；
    # ApiResponse 信封 OM 客户端不解包，会致进度恒 0）
    return ORJSONResponse(result)


@router.get("/kpi/{kpi_fqn}/kpiResult")
async def list_kpi_results_by_fqn(
    kpi_fqn: str,
    limit: int = 50,
    session: AsyncSession = Depends(get_db_session),
):
    """前端 kpi.ts getResult 按 fqn 寻址（OM 形状）——解析实体后复用 id 面"""
    kpi_id = await _resolve_kpi_id_by_fqn(session, kpi_fqn)
    return await list_kpi_results(kpi_id, limit=limit, session=session)


@router.get("/kpi/{kpi_fqn}/latestKpiResult")
async def latest_kpi_result_by_fqn(
    kpi_fqn: str, session: AsyncSession = Depends(get_db_session)
):
    kpi_id = await _resolve_kpi_id_by_fqn(session, kpi_fqn)
    return await latest_kpi_result(kpi_id, session=session)


# ------------------------------------------------------------------
# 批5 I1/I2：Alon 数据洞察消费面（/analytics/dataInsights/*）
# ------------------------------------------------------------------


@router.get(
    "/analytics/dataInsights/system/charts/name/{name}/data",
    response_class=ORJSONResponse,
)
async def get_system_chart_data_alias(name: str, session: AsyncSession = Depends(get_db_session)):
    """I1：OM 路径别名 → OM 裸形状（{results: [{day, count}]}，前端 OM 客户端不做信封解包）"""
    try:
        data = await iks.summary_card_chart(session, name)
    except Exception:  # noqa: BLE001 OM 卡缺失降级为空图
        data = {}
    return ORJSONResponse(data)


@router.get(
    "/analytics/dataInsights/system/charts/listChartData",
    response_class=ORJSONResponse,
)
async def list_chart_data_alias(
    session: AsyncSession = Depends(get_db_session),
    chartNames: str | None = Query(None),
):
    """多图批量（chartNames 逗号分隔）→ OM 裸形状映射（单图缺失为空对象不阻塞批量）"""
    names = [n.strip() for n in (chartNames or "").split(",") if n.strip()]
    result = {}
    for name in names:
        try:
            result[name] = await iks.summary_card_chart(session, name)
        except Exception:  # noqa: BLE001 单图缺失不阻塞批量
            result[name] = {}
    return ORJSONResponse(result)


@router.get("/analytics/dataInsights/charts/aggregate", response_class=ORJSONResponse)
async def aggregate_chart_data(
    session: AsyncSession = Depends(get_db_session),
    dataInsightChartName: str = Query(...),
    dataReportIndex: str | None = Query(None),
    startTs: int | None = Query(None),
    endTs: int | None = Query(None),
    size: int = Query(10, ge=1, le=100),
    team: str | None = Query(None),
    tier: str | None = Query(None),
):
    """I2：Web 分析事件聚合（Alon AppAnalytics 消费面）

    chartName 语义：PageViewsByEntities（实体浏览 TopN）/ DailyActiveUsers（日活
    序列）/ MostActiveUsers（活跃用户 TopN）——基于 om_web_analytic_event 原始
    分钟桶聚合；team/tier 过滤暂不生效（无关联维度，登记）。
    """
    from datetime import datetime, timezone

    from ontology.models.insights import OmWebAnalyticEvent

    conditions = []
    if startTs:
        conditions.append(
            OmWebAnalyticEvent.event_ts
            >= datetime.fromtimestamp(startTs / 1000, tz=timezone.utc)
        )
    if endTs:
        conditions.append(
            OmWebAnalyticEvent.event_ts
            <= datetime.fromtimestamp(endTs / 1000, tz=timezone.utc)
        )
    base = select(OmWebAnalyticEvent)
    if conditions:
        base = base.where(*conditions)

    name = dataInsightChartName
    if name == "PageViewsByEntities":
        rows = (
            await session.execute(
                select(
                    OmWebAnalyticEvent.entity_fqn,
                    OmWebAnalyticEvent.entity_type,
                    func.count().label("count"),
                )
                .where(*(conditions or [true()]))
                .group_by(OmWebAnalyticEvent.entity_fqn, OmWebAnalyticEvent.entity_type)
                .order_by(func.count().desc())
                .limit(size)
            )
        ).all()
        return {
            "data": [
                {
                    "entityFqn": fqn,
                    "entityType": entity_type,
                    "doc_count": int(count),
                    "count": int(count),
                }
                for fqn, entity_type, count in rows
            ]
        }
    if name == "MostActiveUsers":
        rows = (
            await session.execute(
                select(
                    OmWebAnalyticEvent.user_id,
                    func.count().label("count"),
                )
                .where(*(conditions or [true()]))
                .group_by(OmWebAnalyticEvent.user_id)
                .order_by(func.count().desc())
                .limit(size)
            )
        ).all()
        return {
            "data": [
                {"userId": user_id, "doc_count": int(count), "count": int(count)}
                for user_id, count in rows
            ]
        }
    if name == "DailyActiveUsers":
        bucket = func.date_trunc("day", OmWebAnalyticEvent.event_ts).label("day")
        rows = (
            await session.execute(
                select(bucket, func.count(func.distinct(OmWebAnalyticEvent.user_id)).label("count"))
                .where(*(conditions or [true()]))
                .group_by(bucket)
                .order_by(bucket)
                .limit(size * 31)
            )
        ).all()
        return {
            "data": [
                {"date": day.isoformat(), "count": int(count), "doc_count": int(count)}
                for day, count in rows
            ]
        }
    raise HTTPException(status_code=400, detail=f"不支持的聚合图: {name}")
