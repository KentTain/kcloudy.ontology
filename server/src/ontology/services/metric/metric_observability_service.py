"""metric 健康度 rollup（OM MetricObservabilityBuilder 2.0.7 对齐）

由指标直连上游 Table 的质量测试聚合出健康带（Healthy≥90 / AtRisk≥75 /
Degraded，无终态结果=Unknown）、维度分、未决事件、源覆盖与逐资产明细。
下游资产只消费指标不供数，不参与聚合（OM 同语义）。

本项目适配（与 OM 的差异点）：
- 表↔用例关联：OM 为 Table CONTAINS TestSuite→TestCase 边链，本项目走
  testCase.payload.entityLink（``<#E::table::{fqn}>``，basic 套件形态）直挂
- 维度：取 testDefinition.payload.dataQualityDimension，缺省 NoDimension
- 事件：om_incident_status 按 (case_fqn, state_id) 取最新记录，非 Resolved 即未决
- 逐资产可见性断言（OM ViewBasic）由 iam 权限码在端点层承担，rollup 不做行级裁剪
"""

import time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityValidationError
from ontology.common.jsonb_utils import jsonb_extract_text
from ontology.entities import METRIC_SPEC
from ontology.models.quality import (
    OmIncidentStatus,
    OmTestCaseResult,
    OmTestDefinitionEntity,
    TestCaseEntity,
)
from ontology.services.metric.metric_asset_service import metric_asset_service

HEALTHY_THRESHOLD = 90.0
AT_RISK_THRESHOLD = 75.0
MAX_OBSERVABILITY_ASSET_DETAILS = 1_000
NO_DIMENSION = "NoDimension"

_TERMINAL_STATUSES = ("Success", "Failed", "Aborted")

_REASON_NO_LINKED = "NoLinkedAssets"
_REASON_NO_UPSTREAM = "NoUpstreamTables"
_REASON_NO_TERMINAL = "NoTerminalResults"
_REASON_PARTIAL = "PartialDetails"


def _now_ms() -> int:
    return int(time.time() * 1000)


def _to_ms(value) -> int | None:
    return None if value is None else int(value.timestamp() * 1000)


def _entity_ref(entity_type: str, entity) -> dict:
    return {
        "id": entity.id,
        "type": entity_type,
        "name": entity.name,
        "fullyQualifiedName": entity.fully_qualified_name,
        "displayName": (entity.payload or {}).get("displayName"),
    }


def _ref_dict(ref: dict, keep: tuple[str, ...] | None = None) -> dict:
    if keep is None:
        return dict(ref)
    return {key: ref[key] for key in keep if key in ref}


def _health_for(score: float | None) -> str:
    if score is None:
        return "Unknown"
    if score >= HEALTHY_THRESHOLD:
        return "Healthy"
    if score >= AT_RISK_THRESHOLD:
        return "AtRisk"
    return "Degraded"


class MetricObservabilityService:
    """指标健康度聚合（observability 端点读面）"""

    async def build(self, session: AsyncSession, metric) -> dict:
        edge_count = await metric_asset_service.count_linked_assets(session, metric.id)
        if edge_count > MAX_OBSERVABILITY_ASSET_DETAILS:
            raise EntityValidationError(
                f"Metric observability 支持最多 {MAX_OBSERVABILITY_ASSET_DETAILS} 条"
                "挂接资产，请改用分页 /assets 端点逐段检查"
            )
        linked = (await metric_asset_service.list_assets(session, metric))[0]
        upstream_refs = sorted(
            (
                item["asset"]
                for item in linked
                if item["direction"] == "upstream" and item["asset"]["type"] == "table"
            ),
            key=lambda ref: ref["id"],
        )
        observations = await self._load_observations(session, upstream_refs)
        incidents = await self._load_incidents(session, observations)
        return self._summarize(
            metric,
            linked,
            upstream_refs,
            observations,
            incidents,
        )

    async def _load_observations(
        self, session: AsyncSession, upstream_refs: list[dict]
    ) -> list[dict]:
        if not upstream_refs:
            return []
        links = [f"<#E::table::{ref['fullyQualifiedName']}>" for ref in upstream_refs]
        table_by_link = dict(zip(links, upstream_refs))
        cases = (
            await session.execute(
                select(TestCaseEntity).where(
                    TestCaseEntity.deleted.is_(False),
                    jsonb_extract_text(TestCaseEntity.payload, "entityLink").in_(links),
                )
            )
        ).scalars().all()
        if not cases:
            return []
        definition_by_fqn = await self._load_definitions(session, cases)
        latest_by_case = await self._latest_results(
            session, [case.fully_qualified_name for case in cases]
        )
        observations: list[dict] = []
        for case in cases:
            table_ref = table_by_link.get(
                (case.payload or {}).get("entityLink")
            )
            if table_ref is None:
                continue
            definition = definition_by_fqn.get(self._definition_fqn(case))
            dimension = NO_DIMENSION
            if definition is not None:
                dimension = (
                    (definition.payload or {}).get("dataQualityDimension")
                    or NO_DIMENSION
                )
            observations.append(
                {
                    "asset": table_ref,
                    "case_ref": _entity_ref("testCase", case),
                    "dimension": dimension,
                    "latest": latest_by_case.get(case.fully_qualified_name),
                }
            )
        return observations

    async def _load_definitions(self, session: AsyncSession, cases) -> dict:
        fqns = {
            fqn
            for fqn in (self._definition_fqn(case) for case in cases)
            if fqn
        }
        if not fqns:
            return {}
        rows = (
            await session.execute(
                select(OmTestDefinitionEntity).where(
                    OmTestDefinitionEntity.deleted.is_(False),
                    OmTestDefinitionEntity.fully_qualified_name.in_(fqns),
                )
            )
        ).scalars().all()
        return {row.fully_qualified_name: row for row in rows}

    @staticmethod
    def _definition_fqn(case) -> str | None:
        definition = (case.payload or {}).get("testDefinition")
        if isinstance(definition, dict):
            return definition.get("fullyQualifiedName")
        if isinstance(definition, str):
            return definition
        return None

    @staticmethod
    async def _latest_results(session: AsyncSession, case_fqns: list[str]) -> dict:
        if not case_fqns:
            return {}
        rows = (
            await session.execute(
                select(
                    OmTestCaseResult.case_fqn,
                    OmTestCaseResult.status,
                    OmTestCaseResult.timestamp,
                )
                .where(OmTestCaseResult.case_fqn.in_(case_fqns))
                .order_by(OmTestCaseResult.case_fqn, OmTestCaseResult.timestamp.desc())
            )
        ).all()
        latest: dict[str, dict] = {}
        for case_fqn, status, timestamp in rows:
            if case_fqn not in latest:
                latest[case_fqn] = {"status": status, "timestamp": _to_ms(timestamp)}
        return latest

    async def _load_incidents(self, session: AsyncSession, observations) -> list[dict]:
        observation_by_case = {
            obs["case_ref"]["fullyQualifiedName"]: obs for obs in observations
        }
        case_fqns = list(observation_by_case)
        if not case_fqns:
            return []
        rows = (
            await session.execute(
                select(OmIncidentStatus)
                .where(OmIncidentStatus.case_fqn.in_(case_fqns))
                .order_by(OmIncidentStatus.created_at, OmIncidentStatus.id)
            )
        ).scalars().all()
        latest_by_key: dict[tuple[str, str], object] = {}
        for row in rows:
            latest_by_key[(row.case_fqn, row.state_id)] = row
        incidents: list[dict] = []
        seen: set[str] = set()
        for (case_fqn, state_id), row in latest_by_key.items():
            if row.state == "Resolved" or state_id in seen:
                continue
            seen.add(state_id)
            observation = observation_by_case[case_fqn]
            incidents.append(
                {
                    "id": row.state_id,
                    "testCase": observation["case_ref"],
                    "asset": observation["asset"],
                    "severity": None,
                    "status": row.state,
                    "timestamp": _to_ms(row.created_at),
                }
            )
        return incidents

    def _summarize(
        self,
        metric,
        linked: list[dict],
        upstream_refs: list[dict],
        observations: list[dict],
        incidents: list[dict],
    ) -> dict:
        accumulator = _RollupAccumulator()
        for observation in observations:
            accumulator.add(observation)
        score = accumulator.score()
        health = _health_for(score)
        reason = self._reason_for(linked, upstream_refs, score)
        payload: dict = {
            "metric": _entity_ref(METRIC_SPEC.entity_type, metric),
            "health": health,
            "reasonCode": reason,
            "rollupReason": reason,
            "statusCounts": accumulator.status_counts(),
            "sourceCoverage": accumulator.coverage(upstream_refs),
            "partial": False,
            "dimensions": accumulator.dimension_rollups(),
            "assets": accumulator.asset_rollups(upstream_refs),
            "linkedAssets": [
                _ref_dict(item) for item in linked
            ],
            "tests": accumulator.test_results(),
            "incidents": incidents,
            "upstreamAssetCount": len(upstream_refs),
            "evaluatedAssetCount": accumulator.evaluated_asset_count(),
            "evaluatedAt": _now_ms(),
        }
        if score is not None:
            payload["score"] = score
        if accumulator.latest_run_time is not None:
            payload["latestRunTime"] = accumulator.latest_run_time
        return payload

    @staticmethod
    def _reason_for(linked, upstream_refs, score) -> str:
        if not linked:
            return _REASON_NO_LINKED
        if not upstream_refs:
            return _REASON_NO_UPSTREAM
        if score is None:
            return _REASON_NO_TERMINAL
        return _health_for(score)


class _RollupAccumulator:
    """OM RollupAccumulator 对齐：状态计数/维度分/逐资产明细一次遍历累计"""

    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0
        self.aborted = 0
        self.queued = 0
        self.missing = 0
        self.latest_run_time: int | None = None
        self._dimension_counts: dict[str, dict[str, int]] = {}
        self._sources: dict[str, dict] = {}
        self._tests: list[dict] = []

    def add(self, observation: dict) -> None:
        asset_ref = observation["asset"]
        source = self._sources.setdefault(
            asset_ref["id"],
            {
                "asset": asset_ref,
                "activeTests": 0,
                "passed": 0,
                "failed": 0,
                "aborted": 0,
                "latest": None,
            },
        )
        source["activeTests"] += 1
        result = observation["latest"]
        status = (result or {}).get("status")
        if status == "Queued":
            self.queued += 1
        elif status in _TERMINAL_STATUSES:
            if status == "Success":
                self.passed += 1
                source["passed"] += 1
            elif status == "Failed":
                self.failed += 1
                source["failed"] += 1
            else:
                self.aborted += 1
                source["aborted"] += 1
            timestamp = result["timestamp"]
            source["latest"] = max(source["latest"] or timestamp, timestamp)
            self.latest_run_time = max(
                self.latest_run_time or timestamp, timestamp
            )
            counts = self._dimension_counts.setdefault(
                observation["dimension"], {"passed": 0, "failed": 0, "aborted": 0}
            )
            counts["passed" if status == "Success" else "failed" if status == "Failed" else "aborted"] += 1
        else:
            self.missing += 1
        self._tests.append(
            {
                "testCase": observation["case_ref"],
                "asset": asset_ref,
                "dimension": observation["dimension"],
                "status": status,
                "timestamp": (result or {}).get("timestamp"),
            }
        )

    def score(self) -> float | None:
        terminal = self.passed + self.failed + self.aborted
        return None if terminal == 0 else (self.passed / terminal) * 100.0

    def status_counts(self) -> dict:
        terminal = self.passed + self.failed + self.aborted
        return {
            "passed": self.passed,
            "failed": self.failed,
            "aborted": self.aborted,
            "queued": self.queued,
            "missing": self.missing,
            "terminal": terminal,
        }

    def coverage(self, upstream_refs: list[dict]) -> dict:
        tested = sum(1 for source in self._sources.values() if source["activeTests"] > 0)
        percentage = (
            (tested / len(upstream_refs)) * 100.0 if upstream_refs else 0.0
        )
        return {
            "upstreamTables": len(upstream_refs),
            "testedTables": tested,
            "visibleTables": len(upstream_refs),
            "restrictedTables": 0,
            "coveragePercent": percentage,
            "partial": False,
        }

    def evaluated_asset_count(self) -> int:
        return sum(
            1
            for source in self._sources.values()
            if source["passed"] + source["failed"] + source["aborted"] > 0
        )

    def asset_rollups(self, upstream_refs: list[dict]) -> list[dict]:
        rollups = []
        for ref in upstream_refs:
            source = self._sources.get(ref["id"])
            if source is None:
                continue
            terminal = source["passed"] + source["failed"] + source["aborted"]
            asset_score = (
                None if terminal == 0 else (source["passed"] / terminal) * 100.0
            )
            rollup = {
                "asset": source["asset"],
                "health": _health_for(asset_score),
                "total": terminal,
                "passed": source["passed"],
                "failed": source["failed"],
                "aborted": source["aborted"],
                "redacted": False,
            }
            if asset_score is not None:
                rollup["score"] = asset_score
            if source["latest"] is not None:
                rollup["latestRunTime"] = source["latest"]
            rollups.append(rollup)
        return rollups

    def dimension_rollups(self) -> list[dict]:
        rollups = []
        for dimension, counts in self._dimension_counts.items():
            total = counts["passed"] + counts["failed"] + counts["aborted"]
            rollups.append(
                {
                    "dimension": dimension,
                    "total": total,
                    "passed": counts["passed"],
                    "failed": counts["failed"],
                    "aborted": counts["aborted"],
                    "score": (counts["passed"] / total) * 100.0 if total else 0.0,
                }
            )
        return rollups

    def test_results(self) -> list[dict]:
        return list(self._tests)


metric_observability_service = MetricObservabilityService()
