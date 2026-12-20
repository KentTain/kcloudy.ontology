"""质量定义域服务（创建校验；执行态随摄取模块启用）"""

import re

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.common.jsonb_utils import jsonb_extract_text
from ontology.entities import TEST_CASE_SPEC, TEST_DEFINITION_SPEC, TEST_SUITE_SPEC
from ontology.models.quality import TestCaseEntity
from ontology.registry import get_spec_by_collection
from ontology.schemas.quality.quality import TestCaseCreate, TestSuiteCreate
from ontology.services.entity.entity_repository import EntityRepository

# OM entityLink 形态：<#E::{entityType}::{fqn}>
_ENTITY_LINK_RE = re.compile(r"^<#E::(\w+)::([^>]+)>$")


def parse_entity_link(entity_link: str) -> tuple[str, str]:
    """解析 OM entityLink -> (entity_type, fqn)"""
    match = _ENTITY_LINK_RE.match(entity_link)
    if not match:
        raise EntityNotFoundError(f"非法 entityLink: {entity_link}")
    return match.group(1), match.group(2)


def suite_case_condition(suite):
    """D3 双形态成员判定（SQL 条件）：basic=entityLink 匹配挂载实体 / logical=payload.testSuite"""
    suite_payload = suite.payload or {}
    if suite_payload.get("basicEntityReference"):
        return jsonb_extract_text(TestCaseEntity.payload, "entityLink") == (
            f"<#E::table::{suite_payload['basicEntityReference']}>"
        )
    return jsonb_extract_text(
        TestCaseEntity.payload, "testSuite", "fullyQualifiedName"
    ) == suite.fully_qualified_name


class QualityService:
    """定义态质量业务：套件根级、用例挂套件派生 FQN、挂载目标存在性校验"""

    def __init__(self) -> None:
        self.suite_repository = EntityRepository(TEST_SUITE_SPEC)
        self.case_repository: EntityRepository[TestCaseEntity] = EntityRepository(TEST_CASE_SPEC)

    async def create_test_suite(self, session: AsyncSession, body: dict):
        schema = TestSuiteCreate(**body)
        if not schema.name:
            raise ValueError("name 为必填字段")
        payload = {k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName")}
        return await self.suite_repository.create(session, name=schema.name, payload=payload)

    async def create_basic_test_suite(self, session: AsyncSession, body: dict):
        """basic 套件（design D3）：basicEntityReference 必填、FQN={实体FQN}.testSuite、幂等"""
        schema = TestSuiteCreate(**body)
        ref = schema.basicEntityReference
        if not ref:
            raise ValueError("basicEntityReference 为必填字段")
        from ontology.entities import ASSET_SPECS

        target = await EntityRepository(ASSET_SPECS["table"]).get_by_fqn(session, ref)
        if target is None:
            raise EntityNotFoundError(f"挂载实体不存在: {ref}")
        suite_fqn = f"{ref}.testSuite"
        existing = await self.suite_repository.get_by_fqn(session, suite_fqn)
        if existing is not None:
            return existing
        payload = {
            k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName")
        }
        payload["basicEntityReference"] = ref
        return await self.suite_repository.create(
            session,
            name=schema.name or f"{target.name}.testSuite",
            payload=payload,
            fully_qualified_name=suite_fqn,
        )

    async def resolve_filter_test_cases(
        self, session: AsyncSession, case_filter: dict
    ) -> list[TestCaseEntity]:
        """过滤器选择语义（OM 2.0.7 bundleSuiteBulkAddRequestBulkAll 对齐）

        filter 支持 q（name/displayName/description ILIKE）、entityLink 全等、
        columnName（parameterValues.columnName）、testCaseType、includeAllTests
        （真值时忽略其余条件取全量非删用例）与 excludeIds（id 排除）。
        返回集合即挂载集合：与检索一致、排除项剔除、天然去重。
        testCaseStatus 为执行态过滤（本项目执行态独立于定义态），登记不支持、
        透传时忽略——不作为挂载集合的过滤条件。
        """
        model = self.case_repository.model
        conditions: list = [model.deleted.is_(False)]
        if not case_filter.get("includeAllTests"):
            q = str(case_filter.get("q") or "").strip()
            if q:
                pattern = f"%{q}%"
                conditions.append(
                    or_(
                        model.name.ilike(pattern),
                        jsonb_extract_text(model.payload, "displayName").ilike(pattern),
                        jsonb_extract_text(model.payload, "description").ilike(pattern),
                    )
                )
            entity_link = case_filter.get("entityLink")
            if entity_link:
                conditions.append(
                    jsonb_extract_text(model.payload, "entityLink") == str(entity_link)
                )
            column_name = case_filter.get("columnName")
            if column_name:
                conditions.append(
                    jsonb_extract_text(model.payload, "parameterValues", "columnName")
                    == str(column_name)
                )
            case_type = case_filter.get("testCaseType")
            if case_type:
                conditions.append(
                    jsonb_extract_text(model.payload, "testCaseType") == str(case_type)
                )
        exclude_ids = case_filter.get("excludeIds") or []
        if exclude_ids:
            conditions.append(model.id.not_in([str(item) for item in exclude_ids]))
        result = await session.execute(
            select(model).where(*conditions).order_by(model.name)
        )
        return list(result.scalars().all())

    async def mount_logical_test_cases(
        self, session: AsyncSession, test_suite_id: str, test_case_ids: list[str]
    ) -> list:
        """bulk 挂载用例至 logical 套件：逐条校验后原子生效（整批成功才提交）"""
        suite = await self.suite_repository.require_by_id(session, test_suite_id)
        if not test_case_ids:
            raise ValueError("testCaseIds 不能为空")
        cases = []
        for case_id in test_case_ids:
            cases.append(await self.case_repository.require_by_id(session, case_id))
        membership = {
            "id": suite.id,
            "type": "testSuite",
            "fullyQualifiedName": suite.fully_qualified_name,
        }
        for case in cases:
            payload = {**(case.payload or {}), "testSuite": membership}
            await self.case_repository.update_entity(session, case.id, payload=payload)
        return cases

    async def unmount_logical_test_case(
        self, session: AsyncSession, test_suite_id: str, case_id: str
    ):
        """从 logical 套件摘除用例：未挂载返回 404；有 entityLink 者回落实体 basic 套件"""
        suite = await self.suite_repository.require_by_id(session, test_suite_id)
        case = await self.case_repository.require_by_id(session, case_id)
        current = (case.payload or {}).get("testSuite") or {}
        if current.get("fullyQualifiedName") != suite.fully_qualified_name:
            raise EntityNotFoundError(f"用例未挂载至该套件: {case.fully_qualified_name}")
        payload = dict(case.payload or {})
        entity_link = payload.get("entityLink")
        if isinstance(entity_link, str) and entity_link:
            _, table_fqn = parse_entity_link(entity_link)
            payload["testSuite"] = {
                "type": "testSuite",
                "fullyQualifiedName": f"{table_fqn}.testSuite",
            }
        else:
            payload.pop("testSuite", None)
        return await self.case_repository.update_entity(session, case.id, payload=payload)

    async def create_test_case(self, session: AsyncSession, body: dict) -> TestCaseEntity:
        schema = TestCaseCreate(**body)
        entity_link_fqn = await self._validate_case_entity_link(session, schema)
        payload, suite = await self._case_payload(session, body, schema, entity_link_fqn)
        return await self.case_repository.create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=self._case_fqn(schema.name, entity_link_fqn, suite),
        )

    async def upsert_test_case(self, session: AsyncSession, body: dict) -> TestCaseEntity:
        """vendor create_or_update（PUT /dataQuality/testCases）：按 FQN 命中更新"""
        schema = TestCaseCreate(**body)
        entity_link_fqn = await self._validate_case_entity_link(session, schema)
        if entity_link_fqn:
            existing = await self.case_repository.get_by_fqn(
                session, self._case_fqn(schema.name, entity_link_fqn, None)
            )
            if existing is not None:
                payload, _suite = await self._case_payload(
                    session, body, schema, entity_link_fqn
                )
                return await self.case_repository.update_entity(
                    session, existing.id, payload=payload
                )
        return await self.create_test_case(session, body)

    async def _case_payload(
        self,
        session: AsyncSession,
        body: dict,
        schema: TestCaseCreate,
        entity_link_fqn: str | None,
    ) -> tuple[dict, object]:
        suite = await self._resolve_case_suite(session, schema, entity_link_fqn)
        payload = {k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName")}
        payload["testSuite"] = {
            "id": suite.id,
            "type": "testSuite",
            "fullyQualifiedName": suite.fully_qualified_name,
        }
        definition_ref = await self._hydrate_test_definition(
            session, payload.get("testDefinition")
        )
        if definition_ref is not None:
            payload["testDefinition"] = definition_ref
        return payload, suite

    async def _resolve_case_suite(
        self, session: AsyncSession, schema: TestCaseCreate, entity_link_fqn: str | None
    ):
        """显式 testSuite 优先（前端面）；缺省按 entityLink 隐式 get-or-create
        basic 套件（上游 TestCaseRepository.getOrCreateTestSuite 语义，
        vendor CreateTestCaseRequest 无 testSuite 字段）"""
        if schema.testSuite:
            suite = await self.suite_repository.get_by_fqn(session, schema.testSuite)
            if suite is None:
                raise EntityNotFoundError(f"测试套件不存在: {schema.testSuite}")
            return suite
        if entity_link_fqn:
            return await self._get_or_create_basic_suite(session, entity_link_fqn)
        raise ValueError("testSuite 与 entityLink 至少提供其一")

    def _case_fqn(
        self,
        name: str,
        entity_link_fqn: str | None,
        suite,
    ) -> str:
        if entity_link_fqn:
            return f"{entity_link_fqn}.{name}"
        return f"{suite.fully_qualified_name}.{name}"

    async def _hydrate_test_definition(self, session: AsyncSession, ref) -> dict | None:
        """testDefinition 字符串 fqn 解析为引用（vendor CreateTestCaseRequest
        发 fqn 串、TestCase 响应模型要求 EntityReference）"""
        if isinstance(ref, str) and ref:
            definition = await EntityRepository(TEST_DEFINITION_SPEC).get_by_fqn(session, ref)
            if definition is None:
                raise EntityNotFoundError(f"测试定义不存在: {ref}")
            return {
                "id": str(definition.id),
                "type": "testDefinition",
                "fullyQualifiedName": definition.fully_qualified_name,
            }
        return ref if isinstance(ref, dict) else None

    async def _validate_case_entity_link(
        self, session: AsyncSession, schema: TestCaseCreate
    ) -> str | None:
        """挂载目标存在性校验（表/列资产必须真实存在）；返回 entityLink 内 FQN"""
        if not schema.entityLink:
            return None
        entity_type, fqn = parse_entity_link(schema.entityLink)
        from framework.entity.registry import ENTITY_REGISTRY


        spec = ENTITY_REGISTRY.get(entity_type)
        if spec is None:
            raise EntityNotFoundError(f"entityLink 实体类型未知: {entity_type}")
        target = await EntityRepository(spec).get_by_fqn(session, fqn)
        if target is None:
            raise EntityNotFoundError(f"挂载目标不存在: {entity_type}/{fqn}")
        return fqn

    async def _get_or_create_basic_suite(self, session: AsyncSession, entity_link_fqn: str):
        """按 entityLink 表级 FQN get-or-create basic 套件（列级链接上溯表级，
        对齐上游 EntityLink.getEntityFQN）"""
        parts = entity_link_fqn.split(".")
        table_ref = ".".join(parts[:-1]) if len(parts) > 4 else entity_link_fqn
        return await self.create_basic_test_suite(
            session,
            {"name": f"{table_ref}.testSuite", "basicEntityReference": table_ref},
        )


quality_service = QualityService()
