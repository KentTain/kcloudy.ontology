"""ontology 模块描述符单元测试"""

from pathlib import Path

import pytest

from framework.module.loader import discover_modules
from ontology.models import Base
from ontology.module import OntologyModule

# 元数据单中心三级 IA 菜单总数（2026-11-02 去壳定稿；2026-11-03 采集任务直达叶退役；
# 2026-11-20 菜单重排 406281f53：本体应用叶回归本模块菜单，自定义属性叶退役）：
# 8 顶级（5 直达叶 + 市场/治理/观测 3 分组）+ 10 组子叶 = 18
# （双中心壳链删除；前端经模块标签「元数据」组渲染三级：直达叶二级、折叠分组子叶三级）
EXPECTED_MENU_COUNT = 18


@pytest.mark.unit
class TestOntologyModuleDescriptor:
    """模块描述符协议实现"""

    def setup_method(self):
        self.descriptor = OntologyModule()

    def test_module_identity(self):
        assert self.descriptor.name == "ontology"
        assert self.descriptor.schema == "ontology"

    def test_dependencies_cover_tenant_and_iam(self):
        assert "tenant" in self.descriptor.dependencies
        assert "iam" in self.descriptor.dependencies

    def test_get_base_returns_module_base(self):
        assert self.descriptor.get_base() is Base

    def test_get_routers_mounts_entity_collections(self):
        routers = self.descriptor.get_routers()
        prefixes = {prefix for _, prefix, _ in routers}
        assert "/ontology/api/v1/glossaries" in prefixes
        assert "/ontology/api/v1/glossaryTerms" in prefixes

    def test_route_validator_passes_for_capability_routes(self):
        """capability 模式路由与同前缀 extra controller 无 (method, 归一化路径) 冲突"""
        from framework.module.route_validator import validate_route_conflicts

        validate_route_conflicts([self.descriptor])

    def test_capability_routes_precede_greedy_routes(self):
        """FastAPI 按注册顺序匹配：csv/async_delete 模式路由须先于贪婪与单段参数路由"""
        for router, _prefix, _tags in self.descriptor.get_routers():
            paths = [getattr(route, "path", None) for route in router.routes]
            if "/name/{fqn:path}" in paths:
                greedy = paths.index("/name/{fqn:path}")
                for literal in ("/name/{fqn:path}/export", "/name/{fqn:path}/import"):
                    if literal in paths:
                        assert paths.index(literal) < greedy, (
                            f"{literal} 须先于贪婪 FQN 路由注册"
                        )
            if "/{entity_id}" in paths and "/async/{entity_id}" in paths:
                assert paths.index("/async/{entity_id}") < paths.index("/{entity_id}"), (
                    "DELETE /async/{id} 须先于单段参数路由注册"
                )

    def test_module_definition_declares_ontology(self):
        definition = self.descriptor.get_module_definition()
        assert definition.code == "ontology"
        assert definition.menus is not None
        assert definition.permissions is not None

    def test_module_definition_menus_and_permissions(self):
        definition = self.descriptor.get_module_definition()
        # 元数据单中心三级 IA：18 节点（顶级 8 + 组子叶 10；组节点 path 空串）
        assert len(definition.menus) == EXPECTED_MENU_COUNT
        menu_paths = {menu.path for menu in definition.menus}
        assert menu_paths == {
            # 组节点 path 空串（市场/治理/观测 3 分组）
            "",
            # 本体应用叶 2026-11-20 菜单重排（406281f53）回归本模块菜单；
            # 采集任务直达叶已退役（2026-11-03），/ontology/ingestion-tasks 路由保留；
            # 自定义属性叶同期退役，/ontology/custom-properties/table 路由保留
            "/ontology/my-data",
            "/ontology/explore",
            "/ontology/lineage",
            "/ontology/data-insights",
            "/ontology/console/applications",
            "/ontology/observability/data-quality",
            "/ontology/observability/incident-manager",
            "/ontology/observability/alerts",
            "/ontology/observability/test-library",
            "/ontology/data-marketplace/domains",
            "/ontology/data-marketplace/data-product",
            "/ontology/governance/glossary",
            "/ontology/governance/categories",
            "/ontology/governance/metrics",
            "/ontology/tasks",
        }
        assert all(
            permission.code.startswith("ontology:")
            for permission in definition.permissions
        )
        # 每个菜单引用的权限码均已声明
        declared = {permission.code for permission in definition.permissions}
        for menu in definition.menus:
            assert set(menu.permission_codes) <= declared
        # C10-B1 协作域权限码（任务中心菜单挂 read，resolve 三通道挂 write）
        assert "ontology:task:read" in declared
        assert "ontology:task:write" in declared
        # 六分步重构：配置组自定义属性专属可见性码
        assert "ontology:custom-property:read" in declared
        assert "ontology:custom-property:write" in declared

    def test_menus_flat_single_center(self):
        """元数据单中心三级 IA 断言（2026-11-02 去壳定稿；2026-11-03 采集任务叶退役；
        2026-11-20 菜单重排 406281f53：本体应用叶回归、自定义属性叶退役）：
        无顶级壳节点，8 个顶级菜单（5 直达叶 + 市场/治理/观测 3 分组）
        挂模块标签「元数据」组下（直达叶二级、折叠分组子叶三级，见 _LABELLESS_MODULES
        非 member）。"""
        definition = self.descriptor.get_module_definition()
        menus_by_code = {menu.code: menu for menu in definition.menus}

        # 双中心壳链（本体中心/概览/元数据中心）已删除
        for legacy in (
            "ontology.console",
            "ontology.console.overview",
            "ontology.console.applications",
            "ontology.metadata-center",
        ):
            assert legacy not in menus_by_code

        # 顶级节点无壳：path 空串者仅为市场/治理/观测 3 分组（有子节点），
        # 其余 5 个为带权限直达叶；sort 1-8 连续
        top_level = [menu for menu in definition.menus if menu.parent_code is None]
        assert len(top_level) == 8
        assert {menu.code for menu in top_level if not menu.path} == {
            "ontology.data-marketplace",
            "ontology.governance",
            "ontology.observability",
        }
        assert all(
            menu.permission_codes for menu in top_level if menu.path
        )
        top_sorted = sorted(top_level, key=lambda m: m.sort_order)
        assert [menu.code for menu in top_sorted] == [
            "ontology.mydata",
            "ontology.explore",
            "ontology.lineage",
            "ontology.data-insights",
            "ontology.ontology-application",
            "ontology.data-marketplace",
            "ontology.governance",
            "ontology.observability",
        ]
        assert [menu.sort_order for menu in top_sorted] == [1, 2, 3, 4, 5, 6, 7, 8]

        # 观测组内序：数据质控、事件管理、提醒、测试库
        observability_children = sorted(
            (
                menu for menu in definition.menus if menu.parent_code == "ontology.observability"
            ),
            key=lambda m: m.sort_order,
        )
        assert [menu.code for menu in observability_children] == [
            "ontology.quality",
            "ontology.incidents",
            "ontology.alerts",
            "ontology.test-library",
        ]

        # 市场组内序：域、数据产品
        marketplace_children = sorted(
            (
                menu
                for menu in definition.menus
                if menu.parent_code == "ontology.data-marketplace"
            ),
            key=lambda m: m.sort_order,
        )
        assert [menu.code for menu in marketplace_children] == [
            "ontology.domains",
            "ontology.data-products",
        ]

        # 治理组内序：分类、术语库、指标、任务
        governance_children = sorted(
            (
                menu for menu in definition.menus if menu.parent_code == "ontology.governance"
            ),
            key=lambda m: m.sort_order,
        )
        assert [menu.code for menu in governance_children] == [
            "ontology.classifications",
            "ontology.glossaries",
            "ontology.metrics",
            "ontology.tasks",
        ]

        # 特有能力保留：任务审批（治理组）；采集任务叶已退役（2026-11-03）
        assert menus_by_code["ontology.tasks"].path == "/ontology/tasks"

        # 全覆盖：8 顶级 + 10 组子叶（观测 4 + 市场 2 + 治理 4）
        grouped_leaves = 4 + 2 + 4
        assert len(definition.menus) == 8 + grouped_leaves

    def test_collaboration_routers_mounted_at_head(self):
        """域路由先于工厂路由铁律（design §10 头部次序）。T14-T21 工作区域八路由
        （建模/查询/规则/概念/映射/文件库/发布/质量合规，/workspace 顶级路径）前置
        api 面头部，C10 余项 announcements → types → tasks → feed 紧随其后；
        inner 面挂列表头部：批 F 三 agent-tools 路由 + 服务共用化批 A 三新 inner 面
        （shared/provision/ingestion），独立 /inner/v1 前缀与 api 面顺序无关"""
        routers = self.descriptor.get_routers()

        def _paths(index: int) -> set:
            return {route.path for route in routers[index][0].routes} if routers else set()

        assert routers[0][1] == "/ontology/inner/v1/agent-tools", (
            "inner agent 工具面（E2.1）须排首位"
        )
        # 差异补齐批 F：inner 工具面三路由（语义只读/工作区只读补齐/PAT 写面）；
        # 服务共用化批 A：三新 inner 面（shared/provision/ingestion）随 inner 面分组
        # 聚合放置——共占前六位，独立 /inner/v1 前缀与 api 面顺序无关
        for index in range(3):
            assert routers[index][1] == "/ontology/inner/v1/agent-tools", (
                f"inner 工具面第 {index + 1} 位须同为 agent-tools 前缀"
            )
        for index, prefix in ((3, "shared"), (4, "provision"), (5, "ingestion")):
            assert routers[index][1] == f"/ontology/inner/v1/{prefix}", (
                f"第 {index + 1} 位须为 {prefix} 新 inner 面（服务共用化批 A）"
            )
        # 双中心批 A：应用域路由居工作区域之前；workspace 八路由路径已内嵌
        # /ontology/applications/{application_name} 段（deps.current_application 校验）
        assert any(
            route.path == "/ontology/applications" for route in routers[6][0].routes
        ), "api 面第 7 位须为本体应用域路由（批 A）"
        # 批 C/E/F/G：workspace 族（individuals/jobs/shared-library/competency + T14-T21
        # 八路由）全部内嵌应用段前缀，占据第 8 位至 announcements 之前
        announcements_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(route.path == "/announcements" for route in router.routes)
        )
        assert announcements_index >= 12, "workspace 族（含批 C-G 新域）须多于 10 个路由位"
        for index in range(7, announcements_index):
            assert any(
                route.path.startswith("/ontology/applications/{application_name}")
                for route in routers[index][0].routes
            ), f"api 面第 {index} 位须为工作区域路由（应用段前缀）"
        assert "/announcements" in _paths(announcements_index), "announcements 域路由紧随工作区域"
        assert "/types" in _paths(announcements_index + 1), "types 域路由须位于工作区域之后"
        assert "/tasks" in _paths(announcements_index + 2), "tasks 域路由须次之"
        feed_index = next(
            index
            for index, (router, prefix, _tags) in enumerate(routers)
            if any(route.path == "/feed" for route in router.routes)
        )
        assert feed_index == announcements_index + 3, "feed 路由须位于工作区域与 C10 余项之后"

    def test_rules_router_mounted_at_head(self):
        """C13 规则推理域：/rules 顶级单段路径，须先于全部工厂路由挂载"""
        routers = self.descriptor.get_routers()
        rules_index = next(
            index
            for index, (router, prefix, _tags) in enumerate(routers)
            if any(route.path.startswith("/rules") for route in router.routes)
        )
        # 工厂路由（含贪婪 /name/{fqn:path}）的最早出现位置之后不得再挂域路由：
        # rules 须位于首个工厂路由之前
        first_factory_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(getattr(route, "path", "") == "/name/{fqn:path}" for route in router.routes)
        )
        assert rules_index < first_factory_index, "rules 域路由须先于工厂贪婪路由"

    def test_rule_permission_declared(self):
        """C13：规则推理权限码 ontology:rule:read 已声明（菜单叶已收编应用详情
        侧栏，权限码保留供接口鉴权与前端侧栏过滤）"""
        definition = self.descriptor.get_module_definition()
        declared = {permission.code for permission in definition.permissions}
        assert "ontology:rule:read" in declared

    def test_relation_types_router_mounted_at_head(self):
        """C14：/glossaryTermRelationTypes 域路由须先于工厂贪婪路由挂载"""
        routers = self.descriptor.get_routers()
        relation_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(
                getattr(route, "path", "").startswith("/glossaryTermRelationTypes")
                for route in router.routes
            )
        )
        first_factory_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(getattr(route, "path", "") == "/name/{fqn:path}" for route in router.routes)
        )
        assert relation_index < first_factory_index, "关系类型域路由须先于工厂贪婪路由"

    def test_relation_type_permissions_declared_and_menus_unchanged(self):
        """C14：关系类型权限码 +3；菜单计数由八工作台结构测试统一守护"""
        definition = self.descriptor.get_module_definition()
        declared = {permission.code for permission in definition.permissions}
        assert {
            "ontology:relation-type:read",
            "ontology:relation-type:write",
            "ontology:relation-type:delete",
        } <= declared

    def test_glossary_pack_router_mounted_at_head(self):
        """C14：/ontologyPacks 域路由须先于工厂贪婪路由挂载"""
        routers = self.descriptor.get_routers()
        pack_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(
                getattr(route, "path", "").startswith("/ontologyPacks")
                for route in router.routes
            )
        )
        first_factory_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(getattr(route, "path", "") == "/name/{fqn:path}" for route in router.routes)
        )
        assert pack_index < first_factory_index, "本体包域路由须先于工厂贪婪路由"

    def test_glossary_pack_permissions_declared(self):
        """C14：本体包权限码 +2；菜单计数由八工作台结构测试统一守护"""
        definition = self.descriptor.get_module_definition()
        declared = {permission.code for permission in definition.permissions}
        assert {
            "ontology:glossary-pack:read",
            "ontology:glossary-pack:write",
        } <= declared


    def test_task_automation_router_mounted_at_head(self):
        """C14：/taskAutomationRules 域路由须先于工厂贪婪路由挂载"""
        routers = self.descriptor.get_routers()
        automation_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(
                getattr(route, "path", "").startswith("/taskAutomationRules")
                for route in router.routes
            )
        )
        first_factory_index = next(
            index
            for index, (router, _prefix, _tags) in enumerate(routers)
            if any(getattr(route, "path", "") == "/name/{fqn:path}" for route in router.routes)
        )
        assert automation_index < first_factory_index, "任务自动化域路由须先于工厂贪婪路由"

    def test_task_automation_permissions_declared(self):
        """C14：任务自动化权限码 +2（D6 裁定无 delete 码）；菜单计数由结构测试守护"""
        definition = self.descriptor.get_module_definition()
        declared = {permission.code for permission in definition.permissions}
        assert {
            "ontology:task-automation:read",
            "ontology:task-automation:write",
        } <= declared
        assert "ontology:task-automation:delete" not in declared

@pytest.mark.unit
class TestOntologyModuleDiscovery:
    """模块可被加载器发现"""

    def test_discover_modules_finds_ontology(self):
        src_path = Path(__file__).resolve().parents[4] / "src"
        names = [m.name for m in discover_modules(src_path)]
        assert "ontology" in names

    def test_module_definition_default_roles_gradient(self):
        """三档默认角色（2026-10-04，OM 语义梯度）：检阅者全读、治理专员读+治理域写、
        管理员全量。通配符按同步链同款 fnmatch 语义展开后断言梯度不变量。"""
        from fnmatch import fnmatch

        definition = OntologyModule().get_module_definition()
        roles = {role.code: role for role in definition.default_roles}
        assert set(roles) == {"ontologyViewer", "ontologySteward", "ontologyAdmin"}
        assert all(role.is_system for role in roles.values())

        declared = {permission.code for permission in definition.permissions}
        # MI 底座化批 C2：服务/管线三对码迁 meta 模块声明（113 → 107）
        assert len(declared) == 107

        def expand(codes: list[str]) -> set[str]:
            expanded: set[str] = set()
            for code in codes:
                if "*" in code:
                    expanded.update(p for p in declared if fnmatch(p, code))
                else:
                    assert code in declared, f"角色引用的权限不存在: {code}"
                    expanded.add(code)
            return expanded

        viewer = expand(roles["ontologyViewer"].permission_codes)
        steward = expand(roles["ontologySteward"].permission_codes)
        admin = expand(roles["ontologyAdmin"].permission_codes)

        # 梯度不变量：viewer ⊂ steward ⊂ admin（严格包含）
        assert viewer < steward < admin
        assert len(viewer) == 49  # 全资源只读（51 − service/pipeline read 迁 meta）
        assert len(admin) == 107  # 全量（ontology:*:* 通配展开；− 服务/管线三对码）
        assert all(code.endswith(":read") for code in viewer)
        # steward：治理域写权限在册（OM DataSteward 语义映射）
        for code in (
            "ontology:glossary:write",
            "ontology:term:delete",
            "ontology:classification:write",
            "ontology:tag:write",
            "ontology:metric:delete",
            "ontology:lineage:write",
            "ontology:quality:write",
            "ontology:test-definition:write",
            "ontology:incident:write",
            "ontology:task:write",
            "ontology:datacontract:delete",
            "ontology:asset:write",
        ):
            assert code in steward
        # steward：建模/发布/配置面不在册，admin 在册；服务/管线 write 已迁
        # meta 声明（批 C2）不在 declared，不在本断言面
        for code in (
            "ontology:domain:write",
            "ontology:dataproduct:write",
            "ontology:custom-property:write",
            "ontology:glossary-pack:write",
            "ontology:relation-type:write",
            "ontology:template:write",
            "ontology:task-automation:write",
            "ontology:release:write",
            "ontology:compliance:write",
        ):
            assert code not in steward
            assert code in admin
