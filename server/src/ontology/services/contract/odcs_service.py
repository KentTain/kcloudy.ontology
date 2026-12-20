"""ODCS 3.1.0 契约导入/导出/规则用例生成（OM 2.0.7 对齐）

YAML 侧按上游 ODCS v3.1.0 文档形态（kind=DataContract，多 object 按
objectName 选择）；规则落契约 payload.odcsQualityRules（id/arguments 为
3.1.0 增量键）。createTestCases=true（默认）时规则翻为本项目质量用例并
按规则 id 幂等 upsert——用例名=规则 id，缺省 {contractFqn}.{ruleIndex}；
ODCS 管理的用例 payload 记 odcsDataContractFqn 物化键（出站剥除），普通
PATCH 被写守卫 409 拒绝，契约链路更新不受限。
"""

import yaml
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.entities import DATA_CONTRACT_SPEC, TEST_CASE_SPEC
from ontology.models.contract import DataContractEntity
from ontology.registry import get_entity_spec
from ontology.services.entity.entity_repository import EntityRepository

# ODCS kind 常量（上游 odcsKind 枚举唯一值）
_ODCS_KIND = "DataContract"
# 支持的 ODCS API 版本（上游 odcsApiVersion 枚举）
_ODCS_API_VERSIONS = frozenset(
    {"v3.1.0", "v3.0.2", "v3.0.1", "v3.0.0", "v2.2.2", "v2.2.1", "v2.2.0"}
)
# ODCS 3.1.0 library metric 标准 arguments 键（对象开放，四键为标准键）
_ARGUMENT_KEYS = frozenset({"missingValues", "pattern", "properties", "validValues"})


class OdcService:
    """ODCS YAML 导入导出与规则→质量用例同步"""

    def __init__(self) -> None:
        self.contract_repository: EntityRepository = EntityRepository(DATA_CONTRACT_SPEC)
        self.case_repository = EntityRepository(TEST_CASE_SPEC)

    # —— YAML 解析面 ——

    def parse_yaml(self, content: str) -> dict:
        """ODCS YAML → dict（kind/apiVersion 校验；YAML/JSON 同源 safe_load）"""
        try:
            document = yaml.safe_load(content)
        except yaml.YAMLError as error:
            raise EntityValidationError(f"ODCS YAML 解析失败: {error}") from error
        if not isinstance(document, dict) or document.get("kind") != _ODCS_KIND:
            raise EntityValidationError(f"ODCS 文档 kind 必须为 {_ODCS_KIND}")
        api_version = document.get("apiVersion")
        if api_version is not None and api_version not in _ODCS_API_VERSIONS:
            raise EntityValidationError(f"不支持的 ODCS apiVersion: {api_version}")
        return document

    def parse_summary(self, content: str) -> dict:
        """解析预览（前端 OdcsParseResult 形态）"""
        document = self.parse_yaml(content)
        objects = document.get("schema") or []
        if not isinstance(objects, list):
            objects = [objects]
        return {
            "hasMultipleObjects": len(objects) > 1,
            "name": document.get("name"),
            "schemaObjects": [obj.get("name") for obj in objects if isinstance(obj, dict)],
            "status": document.get("status"),
            "version": document.get("version"),
        }

    def _select_object(self, document: dict, object_name: str | None) -> str | None:
        """多 object 文档按 objectName 选择；单 object 直取"""
        objects = document.get("schema") or []
        if not isinstance(objects, list):
            objects = [objects]
        names = [obj.get("name") for obj in objects if isinstance(obj, dict)]
        if object_name:
            if object_name not in names:
                raise EntityNotFoundError(f"ODCS object 不存在: {object_name}")
            return object_name
        return names[0] if names else None

    # —— 导入/更新 ——

    async def _resolve_entity_fqn(self, session: AsyncSession, entity_type: str, entity_id: str) -> str:
        """entityId 兼容 FQN 与 UUID 两形态（fqn 命中优先，回落 id）"""
        repository = EntityRepository(get_entity_spec(entity_type))
        target = await repository.get_by_fqn(session, entity_id)
        if target is None:
            target = await repository.get_by_id(session, entity_id)
        if target is None:
            raise EntityNotFoundError(f"{entity_type} 不存在: {entity_id}")
        return target.fully_qualified_name

    async def import_from_yaml(
        self,
        session: AsyncSession,
        content: str,
        *,
        entity_id: str,
        entity_type: str,
        object_name: str | None = None,
        create_test_cases: bool = True,
    ) -> DataContractEntity:
        """POST 语义：解析 YAML → 契约创建 + 规则用例生成"""
        from ontology.services.contract.contract_service import contract_service

        entity_fqn = await self._resolve_entity_fqn(session, entity_type, entity_id)
        document = self.parse_yaml(content)
        selected = self._select_object(document, object_name)
        contract_name = str(document.get("name") or selected or "odcs-contract")
        body = self._contract_body(document, contract_name)
        body["entity"] = {"type": entity_type, "fullyQualifiedName": entity_fqn}
        contract = await contract_service.create_contract(session, body)
        if create_test_cases:
            await self.sync_test_cases(session, contract)
        return contract

    async def create_or_update_from_yaml(
        self,
        session: AsyncSession,
        content: str,
        *,
        entity_id: str,
        entity_type: str,
        object_name: str | None = None,
        mode: str = "merge",
        create_test_cases: bool = True,
    ) -> DataContractEntity:
        """PUT 语义：mode=merge 合并既有契约区块（非文档区块保留），replace
        整体替换；无既有契约回落创建"""
        from ontology.services.contract.contract_service import contract_service

        entity_fqn = await self._resolve_entity_fqn(session, entity_type, entity_id)
        document = self.parse_yaml(content)
        selected = self._select_object(document, object_name)
        contract_name = str(document.get("name") or selected or "odcs-contract")
        existing = await self.contract_repository.get_by_fqn(
            session, f"{entity_fqn}.{contract_name}"
        )
        body = self._contract_body(document, contract_name)
        body["entity"] = {"type": entity_type, "fullyQualifiedName": entity_fqn}
        if existing is None:
            contract = await contract_service.create_contract(session, body)
        else:
            payload = body if mode == "replace" else {**(existing.payload or {}), **body}
            if mode == "merge" and "quality" not in document:
                # merge 且文档无 quality 段：保留既有规则集（空文档不清空）
                payload["odcsQualityRules"] = (existing.payload or {}).get(
                    "odcsQualityRules", payload.get("odcsQualityRules")
                )
            contract = await self.contract_repository.update_entity(
                session, existing.id, payload=payload
            )
        if create_test_cases:
            await self.sync_test_cases(session, contract)
        return contract

    def _contract_body(self, document: dict, contract_name: str) -> dict:
        """ODCS document → 契约创建体（区块字段透传 + 规则集归一）"""
        body: dict = {
            "name": contract_name,
            "displayName": document.get("displayName") or contract_name,
        }
        description = document.get("description")
        if isinstance(description, dict):
            body["description"] = description.get("purpose")
        elif isinstance(description, str):
            body["description"] = description
        if document.get("apiVersion"):
            body["odcsApiVersion"] = document["apiVersion"]
        if document.get("status"):
            body["odcsStatus"] = document["status"]
        rules = document.get("quality") or []
        if not isinstance(rules, list):
            raise EntityValidationError("quality 规则集须为数组")
        body["odcsQualityRules"] = [self._normalize_rule(rule) for rule in rules]
        return body

    def _normalize_rule(self, rule) -> dict:
        """规则归一：dict/id/arguments 形态校验（非法 400 fail-loud）"""
        if not isinstance(rule, dict):
            raise EntityValidationError("quality 规则须为对象")
        normalized = dict(rule)
        rule_id = normalized.get("id")
        if rule_id is not None and not str(rule_id).strip():
            raise EntityValidationError("quality 规则 id 不得为空白串")
        arguments = normalized.get("arguments")
        if arguments is not None and not isinstance(arguments, dict):
            raise EntityValidationError(
                f"quality 规则 arguments 须为对象: {rule_id or normalized.get('name')}"
            )
        return normalized

    # —— 规则 → 质量用例 ——

    async def sync_test_cases(self, session: AsyncSession, contract: DataContractEntity):
        """契约规则 → 用例幂等 upsert（规则 id 缺省派生名，同 id 更新递增版本）"""
        entity_ref = (contract.payload or {}).get("entity") or {}
        entity_fqn = entity_ref.get("fullyQualifiedName")
        if entity_ref.get("type") != "table":
            raise EntityValidationError(
                f"ODCS 质量期望仅支持 table 契约实体（当前: {entity_ref.get('type')}）"
            )
        suite = await _quality_service().create_basic_test_suite(
            session, {"basicEntityReference": entity_fqn}
        )
        rules = (contract.payload or {}).get("odcsQualityRules") or []
        for index, rule in enumerate(rules):
            name = self._case_name(rule, index, contract)
            await self._upsert_case(session, suite, name, rule, contract)

    def _case_name(self, rule: dict, index: int, contract: DataContractEntity) -> str:
        rule_id = rule.get("id")
        if rule_id:
            return str(rule_id)
        return f"{contract.fully_qualified_name}.{index}"

    async def _upsert_case(
        self,
        session: AsyncSession,
        suite,
        name: str,
        rule: dict,
        contract: DataContractEntity,
    ):
        definition, params = self._rule_to_definition(rule, contract)
        entity_fqn = ((contract.payload or {}).get("entity") or {}).get("fullyQualifiedName")
        column = rule.get("column")
        entity_link = (
            f"<#E::table::{entity_fqn}::columns::{column}>"
            if column
            else f"<#E::table::{entity_fqn}>"
        )
        payload = {
            "testDefinition": definition,
            "entityLink": entity_link,
            "parameterValues": params,
            "displayName": rule.get("name") or name,
            "description": rule.get("description"),
            "odcsDataContractFqn": contract.fully_qualified_name,
            "testSuite": {
                "id": suite.id,
                "type": "testSuite",
                "fullyQualifiedName": suite.fully_qualified_name,
            },
        }
        case_fqn = f"{suite.fully_qualified_name}.{name}"
        existing = await self.case_repository.get_by_fqn(session, case_fqn)
        if existing is not None:
            return await self.case_repository.update_entity(
                session, existing.id, payload=payload
            )
        return await self.case_repository.create(
            session, name=name, payload=payload, fully_qualified_name=case_fqn
        )

    def _rule_to_definition(self, rule: dict, contract: DataContractEntity) -> tuple[str, dict]:
        """ODCS metric/rule 名 → 本项目 testDefinition + parameterValues

        未识别的规则/缺参 400 fail-loud（与结构化检索未知 operator 同语义）。
        """
        column = rule.get("column")
        arguments = rule.get("arguments") or {}
        key = str(rule.get("metric") or rule.get("rule") or "").strip()
        label = rule.get("id") or rule.get("name") or "(未命名)"

        def require_column() -> str:
            if not column:
                raise EntityValidationError(f"规则 {label} 为列级规则，须携带 column")
            return str(column)

        def require_arguments(*keys: str) -> dict:
            missing = [item for item in keys if arguments.get(item) in (None, [], "")]
            if missing:
                raise EntityValidationError(
                    f"规则 {label} 缺少 arguments: {','.join(missing)}"
                )
            return arguments

        def require_list(key_name: str) -> list:
            value = arguments.get(key_name)
            if not isinstance(value, list):
                raise EntityValidationError(
                    f"规则 {label} 的 arguments.{key_name} 须为字符串数组"
                )
            return value

        if key in {"nullValues", "notNull", "noNullValues"}:
            return "columnValuesToBeNotNull", {"columnName": require_column()}
        if key in {"uniqueValues", "duplicateValues", "unique", "noDuplicateValues"}:
            return "columnValuesToBeUnique", {"columnName": require_column()}
        if key == "validValues":
            require_arguments("validValues")
            return "columnValuesToBeInSet", {
                "columnName": require_column(),
                "allowedValues": [str(value) for value in require_list("validValues")],
            }
        if key == "invalidValues":
            require_arguments("pattern")
            return "columnValuesToMatchRegex", {
                "columnName": require_column(),
                "regex": str(arguments["pattern"]),
            }
        if key == "missingValues":
            require_arguments("missingValues")
            return "columnValuesMissingCount", {
                "columnName": require_column(),
                "missingValues": [str(value) for value in require_list("missingValues")],
                "missingCountValue": 0,
            }
        if key in {"rowCount", "rowCountEqual"}:
            value = arguments.get("value")
            if value is not None:
                return "tableRowCountToEqual", {"value": value}
            minimum, maximum = arguments.get("min"), arguments.get("max")
            if minimum is not None or maximum is not None:
                params: dict = {}
                if minimum is not None:
                    params["minValue"] = minimum
                if maximum is not None:
                    params["maxValue"] = maximum
                return "tableRowCountToBeBetween", params
            raise EntityValidationError(f"规则 {label} 缺少 arguments: value 或 min/max")
        raise EntityValidationError(
            f"不支持的 ODCS 规则类型: {key or '缺失'}（契约 {contract.fully_qualified_name} 规则 {label}；"
            f"arguments 标准键: {sorted(_ARGUMENT_KEYS)}）"
        )

    # —— 导出 ——

    async def export_to_yaml(self, session: AsyncSession, contract_id: str) -> str:
        """契约 payload → ODCS v3.1.0 YAML（规则集含 id/arguments 原样回写）"""
        contract = await self.contract_repository.require_by_id(session, contract_id)
        payload = contract.payload or {}
        document: dict = {
            "apiVersion": payload.get("odcsApiVersion") or "v3.1.0",
            "kind": _ODCS_KIND,
            "name": contract.name,
        }
        if payload.get("description"):
            document["description"] = {"purpose": payload["description"]}
        if payload.get("odcsStatus"):
            document["status"] = payload["odcsStatus"]
        entity_ref = payload.get("entity") or {}
        document["schema"] = [{"name": entity_ref.get("fullyQualifiedName") or contract.name}]
        rules = payload.get("odcsQualityRules") or []
        if rules:
            document["quality"] = rules
        return yaml.safe_dump(document, allow_unicode=True, sort_keys=False)


def assert_odcs_case_patchable(payload: dict | None) -> None:
    """PATCH 写守卫（OM 2.0.7 ODCSTestCaseWriteGuard 对齐）：ODCS 契约管理的
    用例仅可经契约链路修改，普通 PATCH 409（工厂控制器调用，此处独立可测）"""
    if (payload or {}).get("odcsDataContractFqn"):
        raise EntityConflictError(
            "该用例由 ODCS 契约管理，仅可经契约导入链路（PUT /dataContracts/odcs/yaml）修改"
        )


def _quality_service():
    from ontology.services.quality.quality_service import quality_service

    return quality_service


odcs_service = OdcService()
