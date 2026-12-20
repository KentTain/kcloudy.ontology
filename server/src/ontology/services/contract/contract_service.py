"""dataContract 契约域服务（实体解析/创建派生/引用校验/读取面/结果/草稿校验）"""

import time
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
)
from ontology.common.jsonb_utils import jsonb_extract_text
from ontology.entities import DATA_CONTRACT_SPEC, DATA_PRODUCT_SPEC, TEST_SUITE_SPEC
from ontology.models.contract import DataContractEntity
from ontology.registry import get_entity_spec
from ontology.schemas.contract.contract import DataContractCreate
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.quality import test_result_service as trs

# OM contractExecutionStatus 枚举（vendor schema type/contractExecutionStatus.json）
CONTRACT_EXECUTION_STATUSES = frozenset(
    {"Running", "Success", "Failed", "PartialSuccess", "Aborted", "Queued"}
)


def _epoch_ms(value) -> int:
    """OM timestamp 形态归一：epoch ms int 直传，ISO 字符串解析，缺省取当前时刻"""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise EntityValidationError(f"非法 timestamp: {value}") from None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp() * 1000)
    return int(time.time() * 1000)


class DataContractService:
    """契约实体创建与跨实体引用解析"""

    def __init__(self) -> None:
        self.repository: EntityRepository = EntityRepository(DATA_CONTRACT_SPEC)

    async def _resolve_entity(self, session: AsyncSession, ref):
        """解析契约 entity 引用（OM EntityReference 形态：type + fqn/id）"""
        if not isinstance(ref, dict) or not ref.get("type"):
            raise EntityValidationError("entity 引用必填且须含 type 字段")
        entity_type = ref["type"]
        try:
            spec = get_entity_spec(entity_type)
        except EntitySpecNotFoundError as error:
            raise EntityValidationError(f"未知契约实体类型: {entity_type}") from error
        repository = EntityRepository(spec)
        fqn = ref.get("fullyQualifiedName")
        if fqn:
            target = await repository.get_by_fqn(session, fqn)
        else:
            target = await repository.get_by_id(session, ref.get("id"))
        if target is None:
            raise EntityNotFoundError(f"契约实体引用不存在: {fqn or ref.get('id')}")
        return spec, target

    async def create_contract(self, session: AsyncSession, body: dict):
        """创建契约：FQN = {entityFQN}.{name}，entity 引用归一化为已解析身份"""
        try:
            schema = DataContractCreate(**body)
        except PydanticValidationError as error:
            raise EntityValidationError(f"契约载荷校验失败: {error}") from error
        spec, target = await self._resolve_entity(session, body.get("entity"))
        payload = {k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName")}
        payload["entity"] = {
            **(body.get("entity") or {}),
            "id": target.id,
            "type": spec.entity_type,
            "fullyQualifiedName": target.fully_qualified_name,
        }
        return await self.repository.create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=f"{target.fully_qualified_name}.{schema.name}",
        )

    # —— 契约读取面（payload JSONB 查询；租户过滤由框架查询拦截器注入） ——

    async def list_by_entity(
        self, session: AsyncSession, entity_fqn: str, *, limit: int = 10, offset: int = 0
    ) -> tuple[list, int]:
        """按被引用实体 FQN 列契约（spec：返回列表，无契约空列表）"""
        condition = (
            DataContractEntity.deleted.is_(False)
            & (
                jsonb_extract_text(
                    DataContractEntity.payload, "entity", "fullyQualifiedName"
                )
                == entity_fqn
            )
        )
        total = (
            await session.execute(
                select(func.count(DataContractEntity.id)).where(condition)
            )
        ).scalar_one()
        rows = (
            await session.execute(
                select(DataContractEntity)
                .where(condition)
                .order_by(DataContractEntity.updated_at.desc())
                .limit(limit)
                .offset(offset)
            )
        ).scalars().all()
        return list(rows), int(total)

    async def search(
        self, session: AsyncSession, q: str, *, limit: int = 10, offset: int = 0
    ) -> tuple[list, int]:
        """名称/显示名 ILIKE 过滤（无检索集群，等价实现 OM search 形态）"""
        condition = DataContractEntity.deleted.is_(False)
        if q:
            pattern = f"%{q}%"
            condition = condition & (
                or_(
                    DataContractEntity.name.ilike(pattern),
                    jsonb_extract_text(DataContractEntity.payload, "displayName").ilike(
                        pattern
                    ),
                )
            )
        total = (
            await session.execute(
                select(func.count(DataContractEntity.id)).where(condition)
            )
        ).scalar_one()
        rows = (
            await session.execute(
                select(DataContractEntity)
                .where(condition)
                .order_by(DataContractEntity.name)
                .limit(limit)
                .offset(offset)
            )
        ).scalars().all()
        return list(rows), int(total)

    async def contract_for_data_product(self, session: AsyncSession, product_id: str):
        """数据产品挂接契约（OM DataProductResource 形态，无契约 404）"""
        product = await EntityRepository(DATA_PRODUCT_SPEC).get_by_id(session, product_id)
        if product is None:
            raise EntityNotFoundError(f"dataProduct 不存在: {product_id}")
        row = (
            await session.execute(
                select(DataContractEntity)
                .where(
                    DataContractEntity.deleted.is_(False)
                    & (jsonb_extract_text(DataContractEntity.payload, "entity", "id") == product_id)
                )
                .order_by(DataContractEntity.updated_at.desc())
                .limit(1)
            )
        ).scalars().first()
        if row is None:
            raise EntityNotFoundError(f"dataProduct 未挂接契约: {product_id}")
        return row

    # —— 结果面 ——

    async def put_result(self, session: AsyncSession, contract_id: str, body: dict):
        """外部评估结果上报：写 payload.latestResult（OM 形态，递增版本）"""
        entity = await self.repository.require_by_id(session, contract_id)
        status = str(body.get("contractExecutionStatus") or "")
        if status not in CONTRACT_EXECUTION_STATUSES:
            raise EntityValidationError(
                f"非法 contractExecutionStatus: {status or '缺失'}"
                f"（允许值: {sorted(CONTRACT_EXECUTION_STATUSES)}）"
            )
        payload = dict(entity.payload or {})
        payload["latestResult"] = {
            "timestamp": _epoch_ms(body.get("timestamp")),
            "status": status,
            "message": body.get("result"),
            "resultId": body.get("id"),
        }
        return await self.repository.update_entity(session, entity.id, payload=payload)

    async def aggregate_results(self, session: AsyncSession, contract) -> dict | None:
        """结果读时聚合（design D2）：绑定套件成员用例最新结果 → percent 与状态，不落库

        无绑定套件返回 None（响应空列表）；全过 Success、有失败 Failed、
        部分通过 PartialSuccess、无任何终态结果 Queued。
        """
        suite_ref = (contract.payload or {}).get("testSuite")
        suite = None
        if isinstance(suite_ref, dict):
            suite_repository = EntityRepository(TEST_SUITE_SPEC)
            if suite_ref.get("id"):
                suite = await suite_repository.get_by_id(session, str(suite_ref["id"]))
            elif suite_ref.get("fullyQualifiedName"):
                suite = await suite_repository.get_by_fqn(
                    session, str(suite_ref["fullyQualifiedName"])
                )
        if suite is None:
            return None
        counts = await trs.execution_summary(session, suite)
        total = int(counts.get("total", 0))
        passed = int(counts.get("success", 0))
        failed = int(counts.get("failed", 0))
        done = passed + failed + int(counts.get("aborted", 0))
        percent = round(passed / total * 100, 2) if total else 0.0
        if total == 0 or done == 0:
            status = "Queued"
        elif failed > 0:
            status = "Failed"
        elif passed == total:
            status = "Success"
        else:
            status = "PartialSuccess"
        timestamp = int(time.time() * 1000)
        result_id = f"agg-{contract.id}"
        message = f"{passed}/{total} checks passed ({percent}%)"
        return {
            "id": result_id,
            "dataContractFQN": contract.fully_qualified_name,
            "timestamp": timestamp,
            "contractExecutionStatus": status,
            "result": message,
            "latestDataContractResult": {"complianceType": "percent", "percent": percent},
            "latestResult": {
                "timestamp": timestamp,
                "status": status,
                "message": message,
                "resultId": result_id,
            },
        }

    # —— 草稿校验面 ——

    async def validate_draft(self, session: AsyncSession, contract_payload: dict) -> list[str]:
        """契约草稿校验（design D3 双端点共用）：entity 引用/testSuite 存在性/
        schema 列名与实体列匹配；返回逐项错误列表（空列表=通过）"""
        errors: list[str] = []
        target = None
        entity_ref = contract_payload.get("entity")
        if not isinstance(entity_ref, dict) or not (
            entity_ref.get("fullyQualifiedName") or entity_ref.get("id")
        ):
            errors.append("entity 引用缺失（须含 fullyQualifiedName 或 id）")
        else:
            if entity_ref.get("fullyQualifiedName"):
                target = await EntityRepository(
                    get_entity_spec(str(entity_ref.get("type") or "table"))
                ).get_by_fqn(session, str(entity_ref["fullyQualifiedName"]))
            else:
                target = await EntityRepository(
                    get_entity_spec(str(entity_ref.get("type") or "table"))
                ).get_by_id(session, str(entity_ref["id"]))
            if target is None:
                errors.append(
                    f"entity 引用不存在: {entity_ref.get('fullyQualifiedName') or entity_ref.get('id')}"
                )
        suite_ref = contract_payload.get("testSuite")
        if suite_ref is not None:
            suite = None
            if isinstance(suite_ref, dict) and (
                suite_ref.get("id") or suite_ref.get("fullyQualifiedName")
            ):
                suite_repository = EntityRepository(TEST_SUITE_SPEC)
                if suite_ref.get("id"):
                    suite = await suite_repository.get_by_id(session, str(suite_ref["id"]))
                else:
                    suite = await suite_repository.get_by_fqn(
                        session, str(suite_ref["fullyQualifiedName"])
                    )
            if suite is None:
                errors.append(
                    f"testSuite 引用不存在: "
                    f"{suite_ref.get('id') if isinstance(suite_ref, dict) else suite_ref}"
                )
        schema_block = contract_payload.get("schema")
        if isinstance(schema_block, list) and target is not None:
            entity_columns = {
                str(column.get("name"))
                for column in (target.payload or {}).get("columns", [])
                if isinstance(column, dict)
            }
            for column in schema_block:
                if not isinstance(column, dict):
                    continue
                name = str(column.get("name") or "")
                if name and name not in entity_columns:
                    errors.append(f"schema 列 {name} 在实体列中不存在")
        return errors


contract_service = DataContractService()
