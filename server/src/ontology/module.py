"""ontology 模块声明"""

from collections.abc import Callable
from datetime import datetime, timezone

from framework.module.definition import (
    MenuDef,
    ModuleDefinition,
    PermissionDef,
    RoleDef,
)
from ontology.models import Base

import ontology.entities  # noqa: F401  显式登记内置实体（Listener/Task 进程注册表可见）
from ontology.services.entity.entity_registrations import (
    register_ontology_entity_registrations,
)

# 能力提供者/全局守卫/写路径观察者进程级登记（批 A11：登记时机显式化，
# 不再依赖 get_routers 内 import ontology.entities 的隐式时序）
register_ontology_entity_registrations()

# 启动自检：实体 spec 登记完整（fail-loud——Listener/Task 进程静默空注册表
# 会让图谱投影/嵌入等按类型解析的消费者直接失明）
from framework.entity.registry import ENTITY_REGISTRY

_MISSING_ENTITY_TYPES = [
    _entity_type
    for _entity_type in (
        "glossaryTerm",
        "tag",
        "table",
        "metric",
        "testSuite",
    )
    if _entity_type not in ENTITY_REGISTRY
]
if _MISSING_ENTITY_TYPES:
    raise RuntimeError(f"ontology 实体登记不完整: {_MISSING_ENTITY_TYPES}")


class OntologyModule:
    """ontology 模块描述符"""

    @property
    def name(self) -> str:
        return "ontology"

    @property
    def schema(self) -> str:
        return "ontology"

    @property
    def dependencies(self) -> list[str]:
        # 依赖 tenant/iam：菜单与权限码经 iam 体系下发，租户上下文来自 tenant 体系
        return ["tenant", "iam", "metadata_ingestion"]

    def get_base(self) -> type:
        return Base

    def get_routers(self) -> list[tuple]:
        import ontology.entities  # noqa: F401  登记内置实体
        from ontology.controllers.entity.entity_controller_factory import (
            build_entity_router,
        )
        from ontology.controllers.glossary.glossary_term_controller import (
            router as term_extra_router,
        )
        from ontology.controllers.inner.agent_tools_controller import (
            router as inner_agent_tools_router,
        )
        from ontology.controllers.inner.agent_tools_workspace_controller import (
            router as inner_agent_tools_workspace_router,
        )
        from ontology.controllers.inner.agent_tools_write_controller import (
            router as inner_agent_tools_write_router,
        )
        from ontology.controllers.inner.provision_controller import (
            router as inner_provision_router,
        )
        from ontology.controllers.inner.task_controller import (
            router as inner_task_router,
        )

        # 服务共用化批 A5-A7：三新 inner 面（framework client 消费）。
        # 独立 /shared /provision /ingestion 前缀与 agent-tools 面及工厂
        # 路由零 (method, path) 交集，挂载顺序无敏感依赖，随 inner 面分组
        # 聚合放置；唯一性由全模块装配 fail-loud 校验兜底
        from ontology.controllers.inner.shared_controller import (
            router as inner_shared_router,
        )
        from ontology.entities import GLOSSARY_SPEC
        from ontology.services.glossary.glossary_service import glossary_term_service
        from ontology.services.glossary.term_relation_service import (
            term_relation_service,
        )

        # glossary CSV 走工厂 csv capability（capability 路由先于贪婪路由注册）
        from ontology.entities import CLASSIFICATION_SPEC, GLOSSARY_TERM_SPEC, TAG_SPEC
        from ontology.services.entity.entity_serializer import enrich_term_count

        # termCount（侧栏「N 个术语/个标签」）：按 FQN 前缀统计子节点，列表+详情读面
        glossary_router = build_entity_router(
            GLOSSARY_SPEC,
            detail_enricher=lambda session, entity, result, fields: enrich_term_count(
                session, [entity], [result], fields, GLOSSARY_TERM_SPEC.model
            ),
            list_enricher=lambda session, entities, results, fields: enrich_term_count(
                session, entities, results, fields, GLOSSARY_TERM_SPEC.model
            ),
        )
        from ontology.services.entity.entity_serializer import enrich_children_count

        # childrenCount（GlossaryTermPicker 术语树 isLeaf 判定）：直接子级数，
        # 缺失时前端把全部术语节点当叶子、二级及以下无法展开（2026-12-03 修复）
        term_router = build_entity_router(
            GLOSSARY_TERM_SPEC,
            create_handler=lambda session, body: glossary_term_service.create_term(
                session, body
            ),
            delete_handler=term_relation_service.delete_term,
            # 术语详情 relatedTerms 读面（边表展开，仅单实体详情端点）
            detail_enricher=term_relation_service.enrich_related_terms,
            list_enricher=lambda session, entities, results, fields: enrich_children_count(
                session, entities, results, fields, GLOSSARY_TERM_SPEC.model
            ),
        )
        from ontology.services.classification.classification_service import tag_service

        classification_router = build_entity_router(
            CLASSIFICATION_SPEC,
            detail_enricher=lambda session, entity, result, fields: enrich_term_count(
                session, [entity], [result], fields, TAG_SPEC.model
            ),
            list_enricher=lambda session, entities, results, fields: enrich_term_count(
                session, entities, results, fields, TAG_SPEC.model
            ),
        )
        tag_router = build_entity_router(
            TAG_SPEC,
            create_handler=lambda session, body: tag_service.create_tag(session, body),
        )
        from ontology.controllers.classification.tag_application_controller import (
            router as tag_application_router,
        )

        # tag 扩展（反馈/识别器）：必须先于 tag 工厂挂载
        # （贪婪 /name/{fqn:path} 会吞 /name/{fqn}/feedback、/recognizers 子路径）
        from ontology.controllers.classification.tag_extension_controller import (
            router as tag_extension_router,
        )
        from ontology.controllers.domain.domain_controller import (
            router as domain_extra_router,
        )
        from ontology.controllers.entity.ownership_controller import (
            router as ownership_router,
        )
        from ontology.controllers.entity.system_controller import (
            router as system_router,
        )
        from ontology.controllers.graph.graph_admin_controller import (
            router as graph_admin_router,
        )
        from ontology.controllers.graph.graph_controller import router as graph_router
        from ontology.controllers.graph.rdf_ontology_controller import (
            router as rdf_ontology_router,
        )
        from ontology.controllers.graph.rdf_resource_controller import (
            router as rdf_resource_router,
        )
        from ontology.controllers.insights.analytics_controller import (
            router as analytics_router,
        )
        from ontology.controllers.insights.insights_events_controller import (
            router as insights_events_router,
        )
        from ontology.controllers.lineage.lineage_controller import (
            router as lineage_router,
        )
        from ontology.controllers.quality.om_alias_controller import (
            router as quality_om_alias_router,
        )
        from ontology.controllers.quality.quality_controller import (
            router as quality_extra_router,
        )
        from ontology.controllers.search.rdf_search_controller import (
            router as rdf_search_router,
        )
        from ontology.controllers.search.search_controller import (
            router as search_router,
        )
        from ontology.entities import (
            ASSET_SPECS,
            ASSET_V2_SPECS,
            DATA_PRODUCT_SPEC,
            DOMAIN_SPEC,
            METRIC_SPEC,
        )
        from ontology.services.asset.asset_service import asset_service
        from ontology.services.domain.domain_service import domain_service
        from ontology.services.metric.metric_asset_service import metric_asset_service
        from ontology.services.metric.metric_service import metric_service

        metric_router = build_entity_router(
            METRIC_SPEC,
            create_handler=lambda session, body: metric_service.create_metric(
                session, body
            ),
            update_handler=lambda session, body, existing: metric_service.update_metric(
                session, body, existing
            ),
            detail_enricher=metric_asset_service.enrich_assets,
        )
        # metric 扩展（自定义单位）：必须先于 metric 工厂挂载
        # （否则 GET /metrics/customUnits 被工厂单段路由 GET /{entity_id} 吞掉）
        from ontology.controllers.metric.metric_controller import (
            router as metric_extra_router,
        )

        domain_router = build_entity_router(
            DOMAIN_SPEC,
            create_handler=lambda session, body: domain_service.create_domain(
                session, body
            ),
        )
        data_product_router = build_entity_router(
            DATA_PRODUCT_SPEC,
            create_handler=lambda session, body: domain_service.create_data_product(
                session, body
            ),
        )
        # 质量定义：套件通用创建 + 用例服务派生；执行端点先于工厂贪婪路由挂载
        # 质量定义：套件通用创建 + 用例服务派生；执行端点先于工厂贪婪路由挂载
        from ontology.entities import TEST_CASE_SPEC, TEST_SUITE_SPEC
        from ontology.services.quality.quality_service import quality_service

        quality_routers = [
            (
                build_entity_router(TEST_SUITE_SPEC),
                "/ontology/api/v1/testSuites",
                ["Ontology - TestSuite"],
            ),
            (
                build_entity_router(
                    TEST_CASE_SPEC,
                    create_handler=lambda session,
                    body: quality_service.create_test_case(session, body),
                ),
                "/ontology/api/v1/testCases",
                ["Ontology - TestCase"],
            ),
        ]

        def _vendor_table_form(payload: dict) -> dict:
            """table 读面出站的 vendor 契约规范化（2026-11-22 事故沉淀）。

            vendor Table pydantic 模型硬校验：columns 元素必须为 dict、列/表
            tags 必须带 labelType/state、owners[].id 必须为 UUID、certification
            必须含 tagLabel.{labelType,state} 与 appliedDate/expiryDate。任意
            写入路径（词表投影/Owner 挂载/认证打标/采集回写）产出的简版形态
            都会让采集 yield 崩溃 → markDeletedTables 对账误软删业务表。
            """
            payload = {**payload, "columns": [c for c in (payload.get("columns") or []) if isinstance(c, dict)]}
            for column in payload["columns"]:
                for tag in column.get("tags") or []:
                    if isinstance(tag, dict):
                        tag.setdefault("labelType", "Manual")
                        tag.setdefault("state", "Confirmed")
            for tag in payload.get("tags") or []:
                if isinstance(tag, dict):
                    tag.setdefault("labelType", "Manual")
                    tag.setdefault("state", "Confirmed")
            # owners 原样透传：owner 引用的正确性由数据侧保证（iam 用户 id
            # 应为 UUID——005 迁移脚本已修正测试数据；保存链路存 iam 真 UUID）。
            # 此处不派生假 UUID 掩盖数据问题（2026-11-22 评审裁定）。
            payload["owners"] = [
                owner for owner in (payload.get("owners") or []) if isinstance(owner, dict)
            ]
            certification = payload.get("certification")
            if isinstance(certification, dict):
                tag_label = certification.get("tagLabel")
                if isinstance(tag_label, dict):
                    tag_label.setdefault("labelType", "Manual")
                    tag_label.setdefault("state", "Confirmed")
                now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                certification.setdefault("appliedDate", now_ms)
                certification.setdefault("expiryDate", now_ms + 365 * 86400 * 1000)
            return payload

        # 资产实体族：create 走 FQN 层级链派生（父容器必须存在）
        # table 响应恒带 columns（缺省空表）：vendor Table 模型 columns 必填，
        # 外键约束回查 referred 表（provision 注册行无列）解析炸会级联
        # deleteStale 误清——空列语义触发 vendor「稍后重试」队列正确兜底
        asset_routers = [
            (
                build_entity_router(
                    spec,
                    create_handler=(
                        lambda session,
                        body,
                        _et=entity_type: asset_service.create_asset(_et, session, body)
                    ),
                    response_transformer=(
                        _vendor_table_form if entity_type == "table" else None
                    ),
                ),
                f"/ontology/api/v1/{spec.collection_path}",
                [f"Ontology - {spec.entity_type}"],
            )
            for entity_type, spec in ASSET_SPECS.items()
        ]
        # 资产实体族 v2（共享单表九类）：query 无父容器、searchIndex 宽匹配
        asset_v2_routers = [
            (
                build_entity_router(
                    spec,
                    create_handler=(
                        lambda session,
                        body,
                        _et=entity_type: asset_service.create_asset_v2(
                            _et, session, body
                        )
                    ),
                ),
                f"/ontology/api/v1/{spec.collection_path}",
                [f"Ontology - {spec.entity_type}"],
            )
            for entity_type, spec in ASSET_V2_SPECS.items()
        ]
        # 数据面端点：先于工厂路由挂载（贪婪 /name/{fqn:path} 会吞子路径，
        # 含 pipelines /name/{fqn:path}/observability 与 /name/{fqn:path}/tasks）
        # 三期子域：extra 控制器先于对应工厂挂载（工厂路由吞子路径/单段路径）
        from ontology.controllers.alerts.alerts_controller import (
            router as alerts_router,
        )
        from ontology.controllers.alerts.notification_template_controller import (
            router as notification_template_router,
        )
        from ontology.controllers.entity.asset_data_plane_controller import (
            router as asset_data_plane_router,
        )
        from ontology.controllers.entity.asset_delete_stale_controller import (
            router as asset_delete_stale_router,
        )
        from ontology.controllers.entity.data_plane_controller import (
            router as data_plane_router,
        )
        from ontology.controllers.entity.governance_data_plane_controller import (
            router as governance_data_plane_router,
        )

        # usage 数据面（vendor usage 管线写面）：先于资产工厂挂载
        from ontology.controllers.entity.usage_controller import (
            router as usage_data_plane_router,
        )
        from ontology.controllers.insights.kpi_insights_controller import (
            router as kpi_insights_router,
        )
        from ontology.controllers.lineage.openlineage_controller import (
            router as openlineage_router,
        )
        from ontology.controllers.quality.test_defs_controller import (
            data_quality_contract_router,
        )
        from ontology.controllers.quality.test_defs_controller import (
            router as test_defs_router,
        )
        from ontology.entities import (
            EVENT_SUBSCRIPTION_SPEC,
            INSIGHT_CHART_SPEC,
            KPI_SPEC,
            NOTIFICATION_TEMPLATE_SPEC,
            TEST_DEFINITION_SPEC,
        )

        subdomain_entity_routers = [
            (
                build_entity_router(spec),
                f"/ontology/api/v1/{spec.collection_path}",
                [f"Ontology - {spec.entity_type}"],
            )
            for spec in (
                EVENT_SUBSCRIPTION_SPEC,
                NOTIFICATION_TEMPLATE_SPEC,
                KPI_SPEC,
                INSIGHT_CHART_SPEC,
                TEST_DEFINITION_SPEC,
            )
        ]

        # KPI 单数别名（2026-11-09 监视轮）：前端 OM 客户端 kpi.ts/my-data.ts
        # 整族按 /kpi 单数形状消费（list/getByName/PATCH），与 /kpis 复数工厂
        # 同 spec 重复构建即可全族别名（build_entity_router 每次独立构建）；
        # include 次序在 kpi_insights_router（/kpi/{fqn}/kpiResult 两段）之后，
        # 字面量尾段路由不受 /name/{fqn:path} 吞段影响
        kpi_singular_alias_router = build_entity_router(KPI_SPEC)

        # 质量 vendor 契约别名（C5 任务 6.1/6.2）：vendored ometa ROUTES 对
        # 质量域固定 /dataQuality 前缀，且读取面按 OM 2.x 实体模型严格
        # model_validate（extra=forbid/EntityReference id 必填/enum 大小写）。
        # 契约 router 独占 /dataQuality 读取面（testCases 列表/testSuites/
        # testDefinitions GET）——工厂原形态同名 GET 与框架路由唯一性校验
        # 冲突（RouteConflictError fail-loud），不得再别名挂载；test_defs
        # 的 testCaseResult 回写在根前缀 include 已覆盖 vendor sink 落点；
        # asset_data_plane 别名补 failedRowsSample（路径唯一无冲突）。
        data_quality_aliases = [
            (
                data_quality_contract_router,
                "/ontology/api/v1/dataQuality",
                ["Ontology - Data Quality Vendor Contract"],
            ),
            # 失败样本回写（vendor sink 失败行样本 PUT/GET/DELETE）
            (
                asset_data_plane_router,
                "/ontology/api/v1/dataQuality",
                ["Ontology - Asset Data Plane (vendor alias)"],
            ),
        ]

        # C8：dataContract 契约实体工厂（创建走契约服务实体引用解析/FQN 派生）
        # 契约 extra 面（entity/search/dataProducts 挂接/results/validate）须先于本工厂挂载
        from ontology.controllers.contract.data_contract_controller import (
            router as data_contract_extra_router,
        )
        from ontology.controllers.contract.odcs_controller import (
            router as odcs_contract_router,
        )
        from ontology.entities import DATA_CONTRACT_SPEC
        from ontology.services.contract.contract_service import contract_service

        contract_routers = [
            (
                data_contract_extra_router,
                "/ontology/api/v1",
                ["Ontology - DataContract Extra"],
            ),
            (
                odcs_contract_router,
                "/ontology/api/v1",
                ["Ontology - ODCS Contract Import"],
            ),
            (
                build_entity_router(
                    DATA_CONTRACT_SPEC,
                    create_handler=lambda session,
                    body: contract_service.create_contract(session, body),
                ),
                "/ontology/api/v1/dataContracts",
                ["Ontology - DataContract"],
            ),
        ]

        # C10-B1 协作域：/tasks、/feed 为顶级单段路径，无工厂贪婪路由冲突，
        # 但按「域路由先于工厂」铁律仍置于返回列表头部
        from ontology.controllers.collaboration.announcement_controller import (
            router as announcements_router,
        )
        from ontology.controllers.collaboration.feed_controller import (
            router as feed_router,
        )

        # C14 任务自动化域：/taskAutomationRules 顶级路径（规则 CRUD）
        from ontology.controllers.collaboration.task_automation_controller import (
            router as task_automation_router,
        )
        from ontology.controllers.collaboration.tasks_controller import (
            router as tasks_router,
        )
        from ontology.controllers.entity.type_controller import router as types_router

        # C14 本体包域：/ontologyPacks 顶级路径（install/upload/清单）
        from ontology.controllers.glossary.glossary_pack_controller import (
            router as glossary_packs_router,
        )

        # C14 术语关系类型注册表：/glossaryTermRelationTypes 顶级路径，
        # 先于工厂贪婪路由挂载（域路由先于工厂铁律）
        from ontology.controllers.glossary.term_relation_type_controller import (
            router as relation_types_router,
        )
        from ontology.controllers.governance.governance_export_controller import (
            router as governance_export_router,
        )

        # C13 规则推理域：/rules 顶级单段路径（读时推理，design §2）
        from ontology.controllers.rule.rule_inference_controller import (
            router as rules_router,
        )

        # 双中心批 A：本体应用域（/ontology/applications CRUD + 图投影），
        # workspace 各控制器路径已内嵌 /ontology/applications/{name} 段并经
        # deps.current_application 依赖校验应用存在
        from ontology.controllers.workspace.workspace_application_controller import (
            router as workspace_application_router,
        )

        # T19 本体文件库：/workspace/artifacts（工件 CRUD + 版本历史 + 下载）
        from ontology.controllers.workspace.workspace_artifact_controller import (
            router as workspace_artifact_router,
        )

        # 双中心批 G：能力问题（CQ）——/ontology/applications/{name}/workspace/competency-*
        from ontology.controllers.workspace.workspace_competency_controller import (
            router as workspace_competency_router,
        )

        # T17 工作区 SKOS 概念：/workspace/concepts 与 /workspace/concept-schemes
        # （SKOS CRUD + 术语库导入），与建模/查询/规则控制器同域前置
        from ontology.controllers.workspace.workspace_concept_controller import (
            router as workspace_concept_router,
        )

        # 双中心批 C1：实例工厂（ABox）——/ontology/applications/{name}/workspace/individuals
        from ontology.controllers.workspace.workspace_individual_controller import (
            router as workspace_individual_router,
        )

        # 双中心批 E：异步任务中心——/ontology/applications/{name}/workspace/jobs
        from ontology.controllers.workspace.workspace_job_controller import (
            router as workspace_job_router,
        )

        # T18 工作区映射与推荐：/workspace/mappings（字段→属性映射 CRUD +
        # suggest 确定性推荐 + review/detail/revisions 治理三端点——多段子路径
        # 与单段 /mappings/{mapping_id} 形状不相交），与建模/概念控制器同域前置
        from ontology.controllers.workspace.workspace_mapping_controller import (
            router as workspace_mapping_router,
        )

        # T14 工作区 TBox 建模：/workspace 顶级路径（Fuseki 持久图 CRUD），
        # 域路由先于工厂铁律置头部
        from ontology.controllers.workspace.workspace_model_controller import (
            router as workspace_model_router,
        )

        # T15 工作区语义查询：/workspace/query/*（语义搜索/证据链/关系路径），
        # 与建模控制器同域前置
        from ontology.controllers.workspace.workspace_query_controller import (
            router as workspace_query_router,
        )

        # T20 版本发布流：/workspace/releases（快照→approve→publish→rollback + diff + 下载）
        from ontology.controllers.workspace.workspace_release_controller import (
            router as workspace_release_router,
        )

        # T16 工作区推理规则：/workspace/rules（规则 CRUD + dry-run/execute），
        # 与建模/查询控制器同域前置
        from ontology.controllers.workspace.workspace_rule_controller import (
            router as workspace_rule_router,
        )

        # 双中心批 F：共享库——/ontology/applications/{name}/shared-library
        from ontology.controllers.workspace.workspace_shared_library_controller import (
            router as workspace_shared_library_router,
        )

        # T21 质量合规：/workspace/validation/* + /workspace/quality-report +
        # /workspace/inference（RDF 结构校验/SHACL 校验与历史/推理），同域前置
        from ontology.controllers.workspace.workspace_validation_controller import (
            router as workspace_validation_router,
        )

        return [
            # Inner API - agent 工具面（E2.1 终裁：LLM 消费专属端点，全 GET 只读；
            # 独立 /inner/v1 前缀与工厂贪婪路由零交集）
            (
                inner_agent_tools_router,
                "/ontology/inner/v1/agent-tools",
                ["Ontology - Inner Agent Tools"],
            ),
            # 差异补齐批 F：工作区只读补齐与写工具面（PAT 门控；只读先于写挂载，
            # 路径 /workspace/* 与既有语义三端点零交集）
            (
                inner_agent_tools_workspace_router,
                "/ontology/inner/v1/agent-tools",
                ["Ontology - Inner Agent Tools"],
            ),
            (
                inner_agent_tools_write_router,
                "/ontology/inner/v1/agent-tools",
                ["Ontology - Inner Agent Tools"],
            ),
            # 服务共用化批 A5：共用写面（10 写族 + rdf-validate，头身份 + 审计收口 gateway）
            (
                inner_shared_router,
                "/ontology/inner/v1/shared",
                ["Ontology - Inner Shared"],
            ),
            # 服务共用化批 A6：原语面（14 provision 端点，租户头 + 无审计）
            (
                inner_provision_router,
                "/ontology/inner/v1/provision",
                ["Ontology - Inner Provision"],
            ),
            # task/listener 瘦身：定时任务触发面（task 薄壳 POST，后台执行）
            (
                inner_task_router,
                "/ontology/inner/v1/tasks",
                ["Ontology - Inner Tasks"],
            ),
            # 双中心批 A：本体应用域（/ontology/applications/*）
            (
                workspace_application_router,
                "/ontology/api/v1",
                ["Ontology - Ontology Application"],
            ),
            # 双中心批 C1：实例工厂（individuals，域路由在 workspace 族内前置）
            (
                workspace_individual_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Individual"],
            ),
            # 双中心批 E：异步任务中心（jobs，注意 {job_id} 路由先于固定段提交路由的次序无冲突）
            (workspace_job_router, "/ontology/api/v1", ["Ontology - Workspace Job"]),
            # 双中心批 F：共享库（shared-library 列表与幂等导入）
            (
                workspace_shared_library_router,
                "/ontology/api/v1",
                ["Ontology - Shared Library"],
            ),
            # 双中心批 G：能力问题（CQ）
            (
                workspace_competency_router,
                "/ontology/api/v1",
                ["Ontology - Competency Questions"],
            ),
            # T14 工作区 TBox 建模（/ontology/applications/{name}/workspace/classes 等）
            (
                workspace_model_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Model"],
            ),
            # T15 工作区语义查询（/workspace/query/*）
            (
                workspace_query_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Query"],
            ),
            # T16 工作区推理规则（/workspace/rules/*）
            (workspace_rule_router, "/ontology/api/v1", ["Ontology - Workspace Rule"]),
            # T17 工作区 SKOS 概念（/workspace/concepts 与 /workspace/concept-schemes）
            (
                workspace_concept_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Concept"],
            ),
            # T18 工作区映射与推荐（/workspace/mappings/*）
            (
                workspace_mapping_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Mapping"],
            ),
            # T19 本体文件库（/workspace/artifacts/*）
            (
                workspace_artifact_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Artifact"],
            ),
            # T20 版本发布流（/workspace/releases/*）
            (
                workspace_release_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Release"],
            ),
            # T21 质量合规（/workspace/validation/* + quality-report + inference）
            (
                workspace_validation_router,
                "/ontology/api/v1",
                ["Ontology - Workspace Validation"],
            ),
            # 公告/自定义属性/任务/会话域（C10 余项）：头部挂载
            # （design §10 顺序 announcements → types → tasks → feed）
            (announcements_router, "/ontology/api/v1", ["Ontology - Announcements"]),
            (types_router, "/ontology/api/v1", ["Ontology - Custom Property Types"]),
            (tasks_router, "/ontology/api/v1", ["Ontology - Tasks"]),
            (feed_router, "/ontology/api/v1", ["Ontology - Feed"]),
            (rules_router, "/ontology/api/v1", ["Ontology - Rules"]),
            (relation_types_router, "/ontology/api/v1", ["Ontology - Relation Types"]),
            (glossary_packs_router, "/ontology/api/v1", ["Ontology - Glossary Packs"]),
            (
                governance_export_router,
                "/ontology/api/v1",
                ["Ontology - Governance Export"],
            ),
            (
                task_automation_router,
                "/ontology/api/v1",
                ["Ontology - Task Automation"],
            ),
            (glossary_router, "/ontology/api/v1/glossaries", ["Ontology - Glossary"]),
            # 治理数据面：先于 glossaryTerms/dataProducts 工厂挂载
            # （贪婪 /name/{fqn:path} 会吞 /name/{fqn}/assets、/inputPorts/add 等子路径）
            (
                governance_data_plane_router,
                "/ontology/api/v1",
                ["Ontology - Governance Data Plane"],
            ),
            (
                term_router,
                "/ontology/api/v1/glossaryTerms",
                ["Ontology - GlossaryTerm"],
            ),
            (
                term_extra_router,
                "/ontology/api/v1/glossaryTerms",
                ["Ontology - GlossaryTerm Extra"],
            ),
            (
                classification_router,
                "/ontology/api/v1/classifications",
                ["Ontology - Classification"],
            ),
            (
                tag_extension_router,
                "/ontology/api/v1/tags",
                ["Ontology - Tag Extension"],
            ),
            (tag_router, "/ontology/api/v1/tags", ["Ontology - Tag"]),
            (
                metric_extra_router,
                "/ontology/api/v1/metrics",
                ["Ontology - Metric Extra"],
            ),
            (metric_router, "/ontology/api/v1/metrics", ["Ontology - Metric"]),
            # C8：domain OM 资产面（/{id}/assets、/name/{fqn:path}/assets 及 add|remove）
            # 必须先于 domain 工厂贪婪路由 GET /domains/name/{fqn:path} 挂载
            (domain_extra_router, "/ontology/api/v1", ["Ontology - Domain Extra"]),
            (domain_router, "/ontology/api/v1/domains", ["Ontology - Domain"]),
            (
                data_product_router,
                "/ontology/api/v1/dataProducts",
                ["Ontology - DataProduct"],
            ),
            (
                tag_application_router,
                "/ontology/api/v1",
                ["Ontology - Tag Application"],
            ),
            (ownership_router, "/ontology/api/v1", ["Ontology - Ownership"]),
            (search_router, "/ontology/api/v1", ["Ontology - Search"]),
            # 语义三端点（C7 D1）：rdf 前缀保 OM 形态，无 RDF 依赖
            (rdf_search_router, "/ontology/api/v1", ["Ontology - RDF Search"]),
            # Web 使用分析（C7 D5）：采集 + dataInsights 查询面
            (analytics_router, "/ontology/api/v1", ["Ontology - Web Analytics"]),
            (lineage_router, "/ontology/api/v1", ["Ontology - Lineage"]),
            (graph_router, "/ontology/api/v1", ["Ontology - Graph"]),
            # Gv6/Gv7（批3b）：RDF 本体面（status/术语图/实体图/导出）与术语关系设置轻量读
            (rdf_ontology_router, "/ontology/api/v1", ["Ontology - RDF Ontology"]),
            # OM 2.0.7 批E：RDF 资源面（实体序列化/sparql 只读与写/推理血缘/术语诊断/图探测）
            (rdf_resource_router, "/ontology/api/v1", ["Ontology - RDF Resource"]),
            # 批4 Q1/Q2：/dataQuality OM 形态别名层（用例/套件/定义/看板聚合/incident）
            (
                quality_om_alias_router,
                "/ontology/api/v1",
                ["Ontology - Quality OM Alias"],
            ),
            (quality_extra_router, "/ontology/api/v1", ["Ontology - Quality Extra"]),
            (
                insights_events_router,
                "/ontology/api/v1",
                ["Ontology - Insights & Events"],
            ),
            # 三期子域 extra 面：先于各自工厂挂载
            # （alerts 相对路径挂集合前缀；test_defs/模板/洞察自带资源前缀挂根；
            #   单段路径 /resources 与贪婪 /name/{fqn:path} 均会被工厂路由吞）
            (
                alerts_router,
                "/ontology/api/v1/eventSubscriptions",
                ["Ontology - Alerts"],
            ),
            (
                notification_template_router,
                "/ontology/api/v1",
                ["Ontology - Notification Templates"],
            ),
            (kpi_insights_router, "/ontology/api/v1", ["Ontology - KPI & Insights"]),
            (test_defs_router, "/ontology/api/v1", ["Ontology - TestCase Extra"]),
            (openlineage_router, "/ontology/api/v1", ["Ontology - OpenLineage"]),
            *quality_routers,
            # 质量 vendor 契约别名：/dataQuality 前缀（vendored ometa 回写与读取面）
            *data_quality_aliases,
            (system_router, "/ontology/api/v1", ["Ontology - System"]),
            (graph_admin_router, "/ontology/console/v1", ["Ontology - Graph Admin"]),
            # 资产族 deleteStale（vendor ometa 契约）：服务/管线路由已迁 mi（批 B6）
            (
                asset_delete_stale_router,
                "/ontology/api/v1",
                ["Ontology - Asset Delete Stale"],
            ),
            (data_plane_router, "/ontology/api/v1", ["Ontology - Data Plane"]),
            (
                usage_data_plane_router,
                "/ontology/api/v1",
                ["Ontology - Usage Data Plane"],
            ),
            (
                asset_data_plane_router,
                "/ontology/api/v1",
                ["Ontology - Asset Data Plane"],
            ),
            *asset_routers,
            *asset_v2_routers,
            *subdomain_entity_routers,
            (
                kpi_singular_alias_router,
                "/ontology/api/v1/kpi",
                ["Ontology - KPI (singular alias)"],
            ),
            *contract_routers,
        ]

    def get_middlewares(self) -> list[type]:
        return []

    def get_lifespan_hooks(self) -> list[Callable]:
        return []

    def get_seeds(self) -> dict[str, Callable]:
        from ontology.migrations.seeds.classification_seed import (
            run as classification_seed_run,
        )
        from ontology.migrations.seeds.tier_certification_seed import (
            run as tier_certification_seed_run,
        )

        return {
            "ontology": classification_seed_run,
            "ontology_tier_certification": tier_certification_seed_run,
        }

    def get_task_setup(self) -> tuple | None:
        from ontology.tasks.setup import cleanup_tasks, setup_tasks

        return (setup_tasks, cleanup_tasks)

    def get_listener_setup(self) -> tuple | None:
        from ontology.listeners.setup import cleanup_listeners, setup_listeners

        return (setup_listeners, cleanup_listeners)

    def get_module_definition(self) -> ModuleDefinition:
        # 菜单按元数据单中心三级组织（2026-11-02 去壳定稿；2026-11-20 标签更名「本体中心」）：
        # 模块标签「元数据」组下，概览/探索/血缘/洞察 4 直达叶与自定义属性叶
        # 为组内二级按钮，市场/治理/观测 3 分组为组内折叠项（子叶三级）。
        # 2026-11-03：采集任务直达叶退役（页面路由保留，pipeline 详情走服务详情页）。
        # 原双中心 IA（2026-11-01）拆除：「本体中心」壳链随唯一业务叶迁资源中心
        # 「本体库」（document.ontology-library，见 document/module.py）；
        # 「元数据中心」壳删除，9 个直接子级升模块顶级（旧 code 经 iam 同步链自动清理）。
        # 2026-11-02：配置中心退役——服务入口迁资源中心「连接库」（document.connections，
        # 见 document/module.py）；通知模板为树内子页不占菜单叶。
        # 2026-11-02：应用详情布局改造——本体工作区 11 叶（本体库/建模/SKOS/映射/实例/
        # 规则/质量/任务/CQ/发布/语义）自菜单树摘除，改由前端应用详情 layout 侧栏承载
        # （ApplicationDetailLayout，权限码保留于权限体系供接口鉴权与侧栏过滤）。
        return ModuleDefinition(
            code="ontology",
            name="本体中心",
            description="OpenMetadata 全量复刻：本体、元数据目录、知识图谱、指标、分类标签",
            icon="Network",
            version="0.1.0",
            menus=[
                MenuDef(
                    clients="vue",
                    code="ontology.mydata",
                    name="概览",
                    path="/ontology/my-data",
                    icon="Home",
                    sort_order=1,
                    # 服务/管线三对码迁 meta 模块声明（批 C2），概览页签读面按资产码过滤
                    permission_codes=["ontology:asset:read","ontology:artifact:read","ontology:artifact:write","ontology:container:read","ontology:container:write","ontology:file:delete","ontology:file:read","ontology:file:write","ontology:mlmodel:read","ontology:mlmodel:write","ontology:model:read","ontology:model:write","ontology:query:read","ontology:query:write","ontology:spreadsheet:delete","ontology:spreadsheet:read","ontology:spreadsheet:write","ontology:worksheet:delete","ontology:worksheet:read","ontology:worksheet:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.explore",
                    name="探索",
                    path="/ontology/explore",
                    icon="Search",
                    sort_order=2,
                    permission_codes=["ontology:asset:read","ontology:directory:delete","ontology:directory:read","ontology:directory:write","ontology:graph:read","ontology:graph:write","ontology:individual:read","ontology:individual:write","ontology:topic:read","ontology:topic:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.lineage",
                    name="血缘关系",
                    path="/ontology/lineage",
                    icon="GitBranch",
                    sort_order=3,
                    permission_codes=["ontology:lineage:read","ontology:lineage:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.data-insights",
                    name="洞察",
                    path="/ontology/data-insights",
                    icon="Lightbulb",
                    sort_order=4,
                    permission_codes=["ontology:insights:read","ontology:chart:read","ontology:chart:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.ontology-application",
                    name="本体应用",
                    path="/ontology/console/applications",
                    icon="AppWindow",
                    sort_order=5,
                    permission_codes=["ontology:ontology-application:read","ontology:cq:read","ontology:cq:write","ontology:mapping:read","ontology:mapping:write","ontology:release:read","ontology:release:write","ontology:rule:read","ontology:rule:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.data-marketplace",
                    name="数据市场",
                    path="",
                    icon="Store",
                    sort_order=6,
                    permission_codes=["ontology:datacontract:delete","ontology:datacontract:read","ontology:datacontract:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.domains",
                    name="域",
                    path="/ontology/data-marketplace/domains",
                    icon="Globe",
                    parent_code="ontology.data-marketplace",
                    sort_order=1,
                    permission_codes=["ontology:domain:read","ontology:domain:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.data-products",
                    name="数据产品",
                    path="/ontology/data-marketplace/data-product",
                    icon="Package",
                    parent_code="ontology.data-marketplace",
                    sort_order=2,
                    permission_codes=["ontology:dataproduct:read","ontology:dataproduct:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.governance",
                    name="数据治理",
                    path="",
                    icon="DatabaseZap",
                    sort_order=7,
                    permission_codes=[],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.classifications",
                    name="分类与标签",
                    path="/ontology/governance/categories",
                    icon="Tags",
                    parent_code="ontology.governance",
                    sort_order=1,
                    permission_codes=["ontology:classification:read","ontology:classification:delete","ontology:classification:write","ontology:tag:read","ontology:tag:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.glossaries",
                    name="术语库",
                    path="/ontology/governance/glossary",
                    icon="BookMarked",
                    parent_code="ontology.governance",
                    sort_order=2,
                    permission_codes=["ontology:glossary:read","ontology:glossary:delete","ontology:glossary:write","ontology:skos:read","ontology:skos:write","ontology:term:delete","ontology:term:read","ontology:term:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.metrics",
                    name="指标与目标",
                    path="/ontology/governance/metrics",
                    icon="CircleGauge",
                    parent_code="ontology.governance",
                    sort_order=3,
                    permission_codes=["ontology:metric:read","ontology:kpi:read","ontology:kpi:write","ontology:metric:delete","ontology:metric:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.tasks",
                    name="任务",
                    path="/ontology/tasks",
                    icon="ListChecks",
                    parent_code="ontology.governance",
                    sort_order=4,
                    permission_codes=["ontology:task:read","ontology:job:read","ontology:job:write","ontology:task:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.observability",
                    name="数据观测",
                    path="",
                    icon="Activity",
                    sort_order=8,
                    permission_codes=[],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.quality",
                    name="数据质控",
                    path="/ontology/observability/data-quality",
                    icon="CircleCheck",
                    parent_code="ontology.observability",
                    sort_order=1,
                    permission_codes=["ontology:quality:read","ontology:compliance:read","ontology:compliance:write","ontology:quality:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.incidents",
                    name="事件管理",
                    path="/ontology/observability/incident-manager",
                    icon="Siren",
                    parent_code="ontology.observability",
                    sort_order=2,
                    permission_codes=["ontology:incident:read","ontology:incident:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.alerts",
                    name="提醒",
                    path="/ontology/observability/alerts",
                    icon="Bell",
                    parent_code="ontology.observability",
                    sort_order=3,
                    permission_codes=["ontology:alert:read","ontology:alert:write"],
                ),
                MenuDef(
                    clients="vue",
                    code="ontology.test-library",
                    name="测试库",
                    path="/ontology/observability/test-library",
                    icon="FlaskConical",
                    parent_code="ontology.observability",
                    sort_order=4,
                    permission_codes=["ontology:test-definition:read","ontology:template:read","ontology:template:write"],
                ),
                # MenuDef(
                #     clients="vue",
                #     code="ontology.custom-properties",
                #     name="自定义属性",
                #     path="/ontology/custom-properties/table",
                #     icon="SlidersHorizontal",
                #     sort_order=9,
                #     permission_codes=["ontology:custom-property:read"],
                # ),
            ],
            default_roles=[
                RoleDef(
                    code="ontologyViewer",
                    name="本体检阅者",
                    description="OM ViewAll 语义：本体模块全部资源只读，可浏览全部页面",
                    permission_codes=["ontology:*:read"],
                    is_system=True,
                ),
                RoleDef(
                    code="ontologySteward",
                    name="本体治理专员",
                    description=(
                        "OM DataSteward 语义：只读 + 治理域编辑——业务语义（术语/分类标签/"
                        "指标）、血缘、质量用例与质量问题、任务协作、数据契约，及资产标注"
                        "（asset:write）；不含数据源接入、域与产品管理、本体建模与设置面"
                    ),
                    permission_codes=[
                        "ontology:*:read",
                        "ontology:glossary:*",
                        "ontology:term:*",
                        "ontology:classification:*",
                        "ontology:tag:*",
                        "ontology:metric:*",
                        "ontology:lineage:*",
                        "ontology:quality:*",
                        "ontology:test-definition:*",
                        "ontology:incident:*",
                        "ontology:task:*",
                        "ontology:datacontract:*",
                        "ontology:asset:write",
                    ],
                    is_system=True,
                ),
                RoleDef(
                    code="ontologyAdmin",
                    name="本体管理员",
                    description="OM isAdmin 语义：本体模块全部权限（含数据源接入、域与产品、本体建模与设置面）",
                    permission_codes=["ontology:*:*"],
                    is_system=True,
                ),
            ],
            permissions=[
                PermissionDef(
                    code="ontology:glossary:read",
                    name="查看术语表",
                    resource="glossary",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:glossary:write",
                    name="编辑术语表",
                    resource="glossary",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:glossary:delete",
                    name="删除术语表",
                    resource="glossary",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:term:read",
                    name="查看术语",
                    resource="term",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:term:write",
                    name="编辑术语",
                    resource="term",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:term:delete",
                    name="删除术语",
                    resource="term",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:classification:read",
                    name="查看分类",
                    resource="classification",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:classification:write",
                    name="编辑分类",
                    resource="classification",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:classification:delete",
                    name="删除分类",
                    resource="classification",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:tag:read",
                    name="查看标签",
                    resource="tag",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:tag:write",
                    name="编辑标签",
                    resource="tag",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:metric:read",
                    name="查看指标",
                    resource="metric",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:metric:write",
                    name="编辑指标",
                    resource="metric",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:metric:delete",
                    name="删除指标",
                    resource="metric",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:domain:read",
                    name="查看域",
                    resource="domain",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:domain:write",
                    name="编辑域",
                    resource="domain",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:quality:read",
                    name="查看质量定义",
                    resource="quality",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:quality:write",
                    name="编辑质量定义",
                    resource="quality",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:insights:read",
                    name="查看数据洞察",
                    resource="insights",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:graph:read",
                    name="查看本体图谱",
                    resource="graph",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:graph:write",
                    name="写入本体图谱",
                    description="SPARQL Update 写端点专用（OM 2.0.7 图写能力；仅本体管理员默认授予）",
                    resource="graph",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:model:read",
                    name="查看本体建模",
                    resource="model",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:model:write",
                    name="编辑本体建模",
                    resource="model",
                    action="write",
                ),
                # 双中心批 A/C：本体应用域与实例工厂（ABox）
                PermissionDef(
                    code="ontology:ontology-application:read",
                    name="查看本体应用",
                    resource="ontology-application",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:ontology-application:write",
                    name="编辑本体应用",
                    resource="ontology-application",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:individual:read",
                    name="查看本体实例",
                    resource="individual",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:individual:write",
                    name="编辑本体实例",
                    resource="individual",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:job:read",
                    name="查看本体任务",
                    resource="job",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:job:write",
                    name="提交本体任务",
                    resource="job",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:shared-library:read",
                    name="查看共享本体",
                    resource="shared-library",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:shared-library:write",
                    name="导入共享本体",
                    resource="shared-library",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:cq:read",
                    name="查看能力问题",
                    resource="cq",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:cq:write",
                    name="管理能力问题",
                    resource="cq",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:lineage:read",
                    name="查看血缘",
                    resource="lineage",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:lineage:write",
                    name="编辑血缘",
                    resource="lineage",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:asset:read",
                    name="浏览数据资产",
                    resource="asset",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:asset:write",
                    name="编辑数据资产",
                    resource="asset",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:dataproduct:read",
                    name="查看数据产品",
                    resource="dataproduct",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:dataproduct:write",
                    name="编辑数据产品",
                    resource="dataproduct",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:topic:read",
                    name="查看主题",
                    resource="topic",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:topic:write",
                    name="编辑主题",
                    resource="topic",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:data-pipeline:read",
                    name="查看数据管线",
                    resource="data-pipeline",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:data-pipeline:write",
                    name="编辑数据管线",
                    resource="data-pipeline",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:mlmodel:read",
                    name="查看机器学习模型",
                    resource="mlmodel",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:mlmodel:write",
                    name="编辑机器学习模型",
                    resource="mlmodel",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:container:read",
                    name="查看存储容器",
                    resource="container",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:container:write",
                    name="编辑存储容器",
                    resource="container",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:stored-procedure:read",
                    name="查看存储过程",
                    resource="stored-procedure",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:stored-procedure:write",
                    name="编辑存储过程",
                    resource="stored-procedure",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:query:read",
                    name="查看查询",
                    resource="query",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:query:write",
                    name="编辑查询",
                    resource="query",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:dashboard-data-model:read",
                    name="查看看板数据模型",
                    resource="dashboard-data-model",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:dashboard-data-model:write",
                    name="编辑看板数据模型",
                    resource="dashboard-data-model",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:search-index:read",
                    name="查看搜索索引",
                    resource="search-index",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:search-index:write",
                    name="编辑搜索索引",
                    resource="search-index",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:chart:read",
                    name="查看图表",
                    resource="chart",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:chart:write",
                    name="编辑图表",
                    resource="chart",
                    action="write",
                ),
                # P3-B Drive 族四类（× read/write/delete = 12 码，101 → 113）
                PermissionDef(
                    code="ontology:file:read",
                    name="查看目录文件",
                    resource="file",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:file:write",
                    name="编辑目录文件",
                    resource="file",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:file:delete",
                    name="删除目录文件",
                    resource="file",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:directory:read",
                    name="查看目录",
                    resource="directory",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:directory:write",
                    name="编辑目录",
                    resource="directory",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:directory:delete",
                    name="删除目录",
                    resource="directory",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:spreadsheet:read",
                    name="查看电子表格",
                    resource="spreadsheet",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:spreadsheet:write",
                    name="编辑电子表格",
                    resource="spreadsheet",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:spreadsheet:delete",
                    name="删除电子表格",
                    resource="spreadsheet",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:worksheet:read",
                    name="查看工作表",
                    resource="worksheet",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:worksheet:write",
                    name="编辑工作表",
                    resource="worksheet",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:worksheet:delete",
                    name="删除工作表",
                    resource="worksheet",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:alert:read",
                    name="查看告警订阅",
                    resource="alert",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:alert:write",
                    name="编辑告警订阅",
                    resource="alert",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:template:read",
                    name="查看通知模板",
                    resource="template",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:template:write",
                    name="编辑通知模板",
                    resource="template",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:kpi:read",
                    name="查看 KPI",
                    resource="kpi",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:kpi:write",
                    name="编辑 KPI",
                    resource="kpi",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:insight-chart:read",
                    name="查看洞察图表",
                    resource="insight-chart",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:insight-chart:write",
                    name="编辑洞察图表",
                    resource="insight-chart",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:test-definition:read",
                    name="查看质量定义",
                    resource="test-definition",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:test-definition:write",
                    name="编辑质量定义",
                    resource="test-definition",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:incident:read",
                    name="查看质量事件",
                    resource="incident",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:incident:write",
                    name="处置质量事件",
                    resource="incident",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:datacontract:read",
                    name="查看数据契约",
                    resource="datacontract",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:datacontract:write",
                    name="编辑数据契约",
                    resource="datacontract",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:datacontract:delete",
                    name="删除数据契约",
                    resource="datacontract",
                    action="delete",
                ),
                PermissionDef(
                    code="ontology:task:read",
                    name="查看任务",
                    resource="task",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:task:write",
                    name="处理任务",
                    resource="task",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:rule:read",
                    name="查看规则推理",
                    resource="rule",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:rule:write",
                    name="管理推理规则",
                    resource="rule",
                    action="write",
                ),
                # T17 SKOS 概念工作台
                PermissionDef(
                    code="ontology:skos:read",
                    name="查看 SKOS 概念",
                    resource="skos",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:skos:write",
                    name="管理 SKOS 概念",
                    resource="skos",
                    action="write",
                ),
                # T18 映射与推荐（挂资产详情语义 Tab）
                PermissionDef(
                    code="ontology:mapping:read",
                    name="查看字段映射",
                    resource="mapping",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:mapping:write",
                    name="管理字段映射",
                    resource="mapping",
                    action="write",
                ),
                # T19 本体文件库（挂本体工作台文件库 Tab）
                PermissionDef(
                    code="ontology:artifact:read",
                    name="查看本体文件",
                    resource="artifact",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:artifact:write",
                    name="管理本体文件",
                    resource="artifact",
                    action="write",
                ),
                # T20 版本发布流（挂本体工作台发布 Tab）
                PermissionDef(
                    code="ontology:release:read",
                    name="查看版本发布",
                    resource="release",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:release:write",
                    name="管理版本发布",
                    resource="release",
                    action="write",
                ),
                # T21 质量合规（挂本体工作台质量合规 Tab：RDF/SHACL 校验 + 推理）
                PermissionDef(
                    code="ontology:compliance:read",
                    name="查看质量与合规",
                    resource="compliance",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:compliance:write",
                    name="管理质量与合规",
                    resource="compliance",
                    action="write",
                ),
                # C14 关系类型注册表（design D6）
                PermissionDef(
                    code="ontology:relation-type:read",
                    name="查看术语关系类型",
                    resource="relation-type",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:relation-type:write",
                    name="编辑术语关系类型",
                    resource="relation-type",
                    action="write",
                ),
                PermissionDef(
                    code="ontology:relation-type:delete",
                    name="删除术语关系类型",
                    resource="relation-type",
                    action="delete",
                ),
                # C14 本体包域（design D6）
                PermissionDef(
                    code="ontology:glossary-pack:read",
                    name="查看本体包",
                    resource="glossary-pack",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:glossary-pack:write",
                    name="安装本体包",
                    resource="glossary-pack",
                    action="write",
                ),
                # C14 任务自动化域（design D6：仅 read/write 两码，删除归 write）
                PermissionDef(
                    code="ontology:task-automation:read",
                    name="查看任务自动化规则",
                    resource="task-automation",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:task-automation:write",
                    name="管理任务自动化规则",
                    resource="task-automation",
                    action="write",
                ),
                # 自定义属性域（菜单六分步重构：配置组显性化的专属可见性码）
                PermissionDef(
                    code="ontology:custom-property:read",
                    name="查看自定义属性",
                    resource="custom-property",
                    action="read",
                ),
                PermissionDef(
                    code="ontology:custom-property:write",
                    name="编辑自定义属性",
                    resource="custom-property",
                    action="write",
                ),
            ],
        )
