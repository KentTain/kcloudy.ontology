/**
 * ontology 模块路由配置（P1 治理核心范围；P2 起按阶段补探索/血缘/图谱/质量）
 */

import type { RouteLocation, RouteLocationRaw, RouteRecordRaw } from "vue-router";

import { useUserStore } from "@/framework/stores";
import { getEntityDetailConfig } from "@/ontology/config/entityDetailRegistry";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import { useOntologyApplicationStore } from "@/ontology/stores/ontology-application";

/** 动态权限守卫：按路由参数 entityType 查注册表权限码，无权限拦截 403 */
function guardEntityDetailRead(to: { params: Record<string, string | string[]> }) {
  const config = getEntityDetailConfig(String(to.params.entityType ?? ""));
  if (!config) return true;
  if (!useUserStore().hasPermission(config.readPermission)) return "/403";
  return true;
}

/** 进入 ontology 路由域时初始化 OM 用户上下文（iam 投影，幂等；Alon auth.guard 语义移植） */
async function guardOmUserInit() {
  const omUser = useMetadataUserStore();
  if (!omUser.user) await omUser.fetchCurrentUser();
  return true;
}

/**
 * 旧平铺工作区路径 redirect 应用详情子视图（应用详情布局改造批 A2）：
 * store 记忆应用优先（含虚拟默认应用），无记忆回应用列表页；query 透传
 * （database-table 详情「查看映射」等入口带 source 参数跳平铺路径）。
 */
function redirectConsoleDetail(child: string) {
  return (to: RouteLocation): RouteLocationRaw => {
    const name = useOntologyApplicationStore().currentName;
    if (!name) return "/ontology/console/applications";
    return {
      path: `/ontology/console/applications/${encodeURIComponent(name)}/${child}`,
      query: to.query ?? {},
      hash: to.hash,
    };
  };
}

export const ontologyRoutes: RouteRecordRaw[] = [
  {
    path: "ontology",
    name: "OntologyRoot",
    component: () => import("@/ontology/pages/OntologyModuleLayout.vue"),
    meta: { requiresAuth: true },
    beforeEnter: guardOmUserInit,
    children: [
      {
        // console 域：本体库应用列表与旧工作区书签 redirect（应用详情走 standalone 路由）
        // 菜单入口已迁资源中心「本体库」（document.ontology-library），面包屑声明跨模块归属链
        path: "console",
        meta: { title: "本体库", requiresAuth: true },
        redirect: "/ontology/console/applications",
        children: [
          {
            path: "applications",
            name: "OntologyConsoleApplications",
            component: () => import("@/ontology/pages/console/applications/index.vue"),
            meta: {
              title: "本体库",
              requiresAuth: true,
              breadcrumb: [{ title: "资源中心", path: "/document/libraries" }, { title: "本体库" }],
            },
          },
          {
            // 应用详情布局改造批 A2：工作区二级菜单迁应用详情侧栏，旧平铺路径 redirect 保书签
            // （本体库并入详情总览页，见批 A4）
            path: "library",
            meta: { title: "本体库", requiresAuth: true },
            redirect: redirectConsoleDetail("dashboard"),
          },
          {
            path: "individuals",
            meta: { title: "实例工厂", requiresAuth: true },
            redirect: redirectConsoleDetail("individuals"),
          },
          {
            path: "modeling",
            meta: { title: "可视化建模", requiresAuth: true },
            redirect: redirectConsoleDetail("modeling"),
          },
          {
            path: "concepts",
            meta: { title: "SKOS 概念", requiresAuth: true },
            redirect: redirectConsoleDetail("concepts"),
          },
          {
            path: "mappings",
            meta: { title: "映射与推荐", requiresAuth: true },
            redirect: redirectConsoleDetail("mappings"),
          },
          {
            path: "rules",
            meta: { title: "规则与推理", requiresAuth: true },
            redirect: redirectConsoleDetail("rules"),
          },
          {
            path: "quality",
            meta: { title: "质量与合规", requiresAuth: true },
            redirect: redirectConsoleDetail("quality"),
          },
          {
            path: "jobs",
            meta: { title: "异步任务中心", requiresAuth: true },
            redirect: redirectConsoleDetail("jobs"),
          },
          {
            path: "releases",
            meta: { title: "版本发布", requiresAuth: true },
            redirect: redirectConsoleDetail("releases"),
          },
          {
            path: "semantic",
            meta: { title: "语义服务", requiresAuth: true },
            redirect: redirectConsoleDetail("semantic"),
          },
          {
            path: "competency-questions",
            meta: { title: "能力问题 · CQ", requiresAuth: true },
            redirect: redirectConsoleDetail("competency-questions"),
          },
        ],
      },
      {
        path: "explore",
        name: "OntologyExplore",
        component: () => import("@/ontology/pages/om/explore.vue"),
        meta: { title: "数据探索", icon: "search", requiresAuth: true },
      },
      {
        path: "glossaries",
        meta: { title: "业务术语", requiresAuth: true },
        redirect: "/ontology/governance/glossary",
      },
      {
        // 批3：治理域（Alon 版）——术语/分类/指标
        path: "governance/glossary",
        name: "OmGlossaryList",
        component: () => import("@/ontology/pages/om/governance/glossary/index.vue"),
        meta: { title: "业务术语", icon: "book-marked", requiresAuth: true },
      },
      {
        path: "governance/glossary/:fqn(.*)",
        name: "OmGlossaryTermDetail",
        // 列表/详情合并页（左树右详情），两条 record 指向同一组件，URL 形态不变
        component: () => import("@/ontology/pages/om/governance/glossary/index.vue"),
        meta: { title: "术语详情", requiresAuth: true },
      },
      {
        path: "governance/categories",
        name: "OmCategoriesList",
        component: () => import("@/ontology/pages/om/governance/categories/index.vue"),
        meta: { title: "分类与标签", icon: "tags", requiresAuth: true },
      },
      {
        path: "governance/categories/:fqn(.*)",
        name: "OmTagDetail",
        component: () => import("@/ontology/pages/om/governance/categories/[...fqn].vue"),
        meta: { title: "标签详情", requiresAuth: true },
      },
      {
        path: "governance/metrics",
        name: "OmMetricsList",
        component: () => import("@/ontology/pages/om/governance/metrics/index.vue"),
        meta: { title: "业务指标", icon: "gauge", requiresAuth: true },
      },
      {
        path: "governance/metrics/:fqn(.*)",
        name: "OmMetricDetail",
        component: () => import("@/ontology/pages/om/governance/metrics/[...fqn].vue"),
        meta: { title: "指标详情", requiresAuth: true },
      },
      {
        path: "classifications",
        meta: { title: "分类与标签", requiresAuth: true },
        redirect: "/ontology/governance/categories",
      },
      {
        path: "metrics",
        meta: { title: "业务指标", requiresAuth: true },
        redirect: "/ontology/governance/metrics",
      },
      {
        // 批6：数据市场（Alon 版）——域/数据产品
        path: "data-marketplace/domains",
        name: "OmDomains",
        component: () => import("@/ontology/pages/om/data-marketplace/domains/index.vue"),
        meta: { title: "域", icon: "globe", requiresAuth: true },
      },
      {
        path: "data-marketplace/domains/:fqn(.*)",
        name: "OmDomainDetail",
        component: () => import("@/ontology/pages/om/data-marketplace/domains/[...fqn].vue"),
        meta: { title: "域详情", requiresAuth: true },
      },
      {
        path: "data-marketplace/data-product",
        name: "OmDataProducts",
        component: () => import("@/ontology/pages/om/data-marketplace/data-product/index.vue"),
        meta: { title: "数据产品", icon: "package", requiresAuth: true },
      },
      {
        path: "data-marketplace/data-product/:fqn(.*)",
        name: "OmDataProductDetail",
        // 列表/详情合并页（左右分栏），两条 record 指向同一组件，URL 形态不变
        component: () => import("@/ontology/pages/om/data-marketplace/data-product/index.vue"),
        meta: { title: "数据产品详情", requiresAuth: true },
      },
      {
        path: "domains",
        meta: { title: "域与数据产品", requiresAuth: true },
        redirect: "/ontology/data-marketplace/domains",
      },
      {
        // 配置中心退役（2026-11-02）：服务迁资源中心连接库、自定义属性升直达叶；
        // 首页路径 redirect 保书签
        path: "settings",
        name: "OmSettingsRedirect",
        meta: { title: "自定义属性", requiresAuth: true },
        redirect: "/ontology/custom-properties/table",
      },
      {
        // 服务列表迁连接库（资源中心菜单叶 document.connections 指向本路由）
        path: "connections",
        name: "OmConnections",
        component: () => import("@/ontology/pages/om/connections/index.vue"),
        meta: { title: "连接库", icon: "cable", requiresAuth: true },
      },
      {
        // 服务列表页已迁连接库，旧路径 redirect 保书签
        path: "settings/service/:tab",
        name: "OmSettingsServiceRedirect",
        meta: { title: "连接库", requiresAuth: true },
        redirect: (to) =>
          `/ontology/connections?type=${encodeURIComponent(String(to.params.tab ?? "databases"))}`,
      },
      {
        path: "settings/service/:tab/:fqn(.*)",
        name: "OmSettingsServiceDetail",
        component: () => import("@/ontology/pages/om/settings/service/[tab]/[fqn].vue"),
        meta: {
          title: "数据源详情",
          requiresAuth: true,
          // 隐藏详情页跨模块归属链（对齐 console/applications 先例）
          breadcrumb: [
            { title: "资源中心", path: "/document/libraries" },
            { title: "连接库", path: "/ontology/connections" },
            { title: "数据源详情" },
          ],
        },
      },
      {
        // T7：通知设置迁订阅通知页内 Tab，旧路径 redirect 落 Tab 保书签
        path: "settings/notifications/alerts",
        meta: { title: "通知设置", requiresAuth: true },
        redirect: "/ontology/observability/alerts?tab=notifications",
      },
      {
        // T7：通知设置详情随页退役，redirect 共用订阅通知详情路由（按 FQN 取数与类型无关）
        path: "settings/notifications/alerts/:alert_id",
        meta: { title: "通知设置详情", requiresAuth: true },
        redirect: (to) =>
          `/ontology/observability/alerts/${encodeURIComponent(String(to.params.alert_id ?? ""))}`,
      },
      {
        // T2：关系类型先迁业务术语页内 Tab，2026-11-02 再改抽屉按钮触发（无独立 URL）
        path: "settings/governance/glossary-term-relations",
        meta: { title: "业务术语", requiresAuth: true },
        redirect: "/ontology/governance/glossary",
      },
      {
        // 配置中心退役（2026-11-02）：自定义属性升元数据中心直达叶，旧路径 redirect 保参数
        path: "settings/custom-properties/:page_key",
        name: "OmSettingsCustomPropertiesRedirect",
        meta: { title: "自定义属性", requiresAuth: true },
        redirect: (to) =>
          `/ontology/custom-properties/${encodeURIComponent(String(to.params.page_key ?? "table"))}`,
      },
      {
        // 自定义属性直达叶（菜单 ontology.custom-properties；23 类薄壳同原设置域包装）
        path: "custom-properties/:page_key",
        name: "OmCustomProperties",
        meta: { title: "自定义属性", requiresAuth: true },
        component: () =>
          import("@/ontology/pages/om/settings/pages").then((m) =>
            m.settingsKeyedPage(
              () =>
                import(
                  "@/ontology/components/om/settings/custom-properties/SettingsCustomPropertiesPage.vue"
                ),
              "page_key",
              "tab-key",
              m.CUSTOM_PROPERTY_PAGES
            )
          ),
      },
      {
        // T2：导入动作迁业务术语页头（本体包/CSV 弹窗），旧路径 redirect；菜单已退役
        path: "model-import",
        meta: { title: "业务术语", requiresAuth: true },
        redirect: "/ontology/governance/glossary",
      },
      {
        path: "services",
        meta: { title: "连接库", requiresAuth: true },
        redirect: "/ontology/connections?type=databases",
      },
      {
        path: "services/new",
        meta: { title: "新建服务", requiresAuth: true },
        redirect: "/ontology/connections?type=databases",
      },
      {
        path: "lineage",
        name: "OntologyLineage",
        component: () => import("@/ontology/pages/om/lineage.vue"),
        meta: { title: "血缘图谱", icon: "git-branch", requiresAuth: true },
      },
      {
        path: "my-data",
        name: "OntologyMyData",
        component: () => import("@/ontology/pages/om/my-data.vue"),
        meta: { title: "我的数据", icon: "user", requiresAuth: true },
      },
      {
        // 双中心批 H2：T9 总览组装页退役——内容与 data-insights 同源，redirect 保书签
        path: "overview",
        name: "OmOverviewRedirect",
        meta: { title: "总览", requiresAuth: true },
        redirect: "/ontology/my-data",
      },
      {
        // 批1：数据库资产详情链（Alon 专属详情页；fqn 为多段点分路径）
        path: "database/:fqn(.*)",
        name: "OmDatabaseDetail",
        component: () => import("@/ontology/pages/om/database/[...fqn].vue"),
        meta: { title: "数据库详情", requiresAuth: true },
      },
      {
        path: "database-schema/:fqn(.*)",
        name: "OmDatabaseSchemaDetail",
        component: () => import("@/ontology/pages/om/database-schema/[...fqn].vue"),
        meta: { title: "Schema 详情", requiresAuth: true },
      },
      {
        path: "database-table/:fqn(.*)",
        name: "OmDatabaseTableDetail",
        component: () => import("@/ontology/pages/om/database-table/[...fqn].vue"),
        meta: { title: "数据表详情", requiresAuth: true },
      },
      {
        // 工作流详情页（元数据中心服务详情页族批 B3）：整页 URL 直达；
        // 与既有 pipelines → ingestion-tasks、pipelines/new 两条静态 redirect
        // 不冲突（vue-router 静态段优先于动态段）
        path: "pipelines/:fqn(.*)",
        name: "OmPipelineDetail",
        component: () => import("@/ontology/pages/om/pipeline/[...fqn].vue"),
        meta: { title: "工作流详情", requiresAuth: true },
      },
      {
        // 主题详情页（元数据中心服务详情页族批 C3）：整页 URL 直达
        path: "topics/:fqn(.*)",
        name: "OmTopicDetail",
        component: () => import("@/ontology/pages/om/topic/[...fqn].vue"),
        meta: { title: "主题详情", requiresAuth: true },
      },
      {
        // 仪表板详情页（元数据中心详情页族第二批 批 A）：整页 URL 直达
        path: "dashboards/:fqn(.*)",
        name: "OmDashboardDetail",
        component: () => import("@/ontology/pages/om/dashboard/[...fqn].vue"),
        meta: { title: "仪表板详情", requiresAuth: true },
      },
      {
        // 模型详情页（元数据中心详情页族第二批 批 B）：整页 URL 直达
        path: "mlmodels/:fqn(.*)",
        name: "OmMlModelDetail",
        component: () => import("@/ontology/pages/om/mlmodel/[...fqn].vue"),
        meta: { title: "模型详情", requiresAuth: true },
      },
      {
        // 容器详情页（元数据中心详情页族第三批 批 A）：整页 URL 直达
        path: "containers/:fqn(.*)",
        name: "OmContainerDetail",
        component: () => import("@/ontology/pages/om/container/[...fqn].vue"),
        meta: { title: "容器详情", requiresAuth: true },
      },
      {
        // 搜索索引详情页（元数据中心详情页族第三批 批 B）：整页 URL 直达
        path: "search-indexes/:fqn(.*)",
        name: "OmSearchIndexDetail",
        component: () => import("@/ontology/pages/om/search-index/[...fqn].vue"),
        meta: { title: "搜索索引详情", requiresAuth: true },
      },
      {
        path: "api-collection/:fqn(.*)",
        name: "OmApiCollectionDetail",
        component: () => import("@/ontology/pages/om/api-collection/[...fqn].vue"),
        meta: { title: "API 集合详情", requiresAuth: true },
      },
      {
        path: "graph",
        meta: { title: "本体图谱", requiresAuth: true },
        redirect: "/ontology/console/modeling",
      },
      {
        // 双中心批 H2：本体建模聚合页退役（TBox 面板迁 console/modeling，其余 Tab 职能随各 console 页拆解）
        path: "governance/ontology",
        name: "OmOntologyExplorerRedirect",
        meta: { title: "本体建模", requiresAuth: true },
        redirect: "/ontology/console/modeling",
      },
      {
        // 批4：可观测域（Alon 版）——数据质控/事件管理/提醒/测试库
        path: "observability/data-quality",
        name: "OmDataQuality",
        component: () => import("@/ontology/pages/om/observability/data-quality.vue"),
        meta: { title: "数据质控", icon: "shield-check", requiresAuth: true },
      },
      {
        path: "observability/incident-manager",
        name: "OmIncidentManager",
        component: () => import("@/ontology/pages/om/observability/incident-manager.vue"),
        meta: { title: "质量问题", icon: "siren", requiresAuth: true },
      },
      {
        path: "observability/alerts",
        name: "OmAlerts",
        component: () => import("@/ontology/pages/om/observability/alerts.vue"),
        meta: { title: "订阅通知", icon: "bell", requiresAuth: true },
      },
      {
        path: "observability/alerts/:alert_id",
        name: "OmAlertDetail",
        component: () => import("@/ontology/pages/om/observability/alerts/[alert_id].vue"),
        meta: { title: "订阅通知详情", requiresAuth: true },
      },
      {
        // 双中心批 H2：测试库恢复独立页（菜单叶；T6 Tab 迁移保留 redirect 兼容旧书签）
        path: "observability/test-library",
        name: "OmTestLibrary",
        component: () => import("@/ontology/pages/om/observability/test-library.vue"),
        meta: { title: "测试库", icon: "flask-conical", requiresAuth: true },
      },
      {
        path: "quality",
        meta: { title: "质量测试", requiresAuth: true },
        redirect: "/ontology/observability/data-quality",
      },
      {
        path: "incidents",
        meta: { title: "质量事件", requiresAuth: true },
        redirect: "/ontology/observability/incident-manager",
      },
      {
        path: "alerts",
        meta: { title: "订阅通知", requiresAuth: true },
        redirect: "/ontology/observability/alerts",
      },
      {
        path: "test-definitions",
        meta: { title: "质量定义库", requiresAuth: true },
        // 批 H2：测试库恢复独立页，旧路径 redirect 回真页
        redirect: "/ontology/observability/test-library",
      },
      {
        // 双中心批 H2：洞察四页恢复（菜单叶「洞察」；批5 组件族原样回归）
        path: "data-insights",
        name: "OmDataInsights",
        component: () => import("@/ontology/pages/om/data-insights/index.vue"),
        meta: { title: "数据洞察", requiresAuth: true },
      },
      {
        path: "data-insights/data-assets",
        name: "OmDataInsightsAssets",
        component: () => import("@/ontology/pages/om/data-insights/data-assets/index.vue"),
        meta: { title: "数据资产洞察", requiresAuth: true },
      },
      {
        path: "data-insights/app-analytics",
        name: "OmDataInsightsAppAnalytics",
        component: () => import("@/ontology/pages/om/data-insights/app-analytics/index.vue"),
        meta: { title: "应用分析", requiresAuth: true },
      },
      {
        path: "data-insights/kpi",
        name: "OmDataInsightsKpi",
        component: () => import("@/ontology/pages/om/data-insights/kpi/index.vue"),
        meta: { title: "治理目标", requiresAuth: true },
      },
      {
        // T9：原指数据资产洞察页，批 H2 恢复洞察真页
        path: "insights",
        meta: { title: "数据洞察", requiresAuth: true },
        redirect: "/ontology/data-insights",
      },
      {
        path: "notification-templates",
        name: "OntologyNotificationTemplates",
        component: () => import("@/ontology/pages/quality/NotificationTemplatesPage.vue"),
        meta: { title: "通知模板", icon: "mail", requiresAuth: true },
      },
      {
        path: "kpis",
        meta: { title: "治理目标", requiresAuth: true },
        redirect: "/ontology/governance/metrics?tab=kpis",
      },
      {
        // T5 采集任务聚合页：数据资产组叶，跨服务 ingestionPipelines 直 list
        path: "ingestion-tasks",
        name: "OmIngestionTasks",
        component: () => import("@/ontology/pages/om/ingestion-tasks.vue"),
        meta: { title: "采集任务", requiresAuth: true },
      },
      {
        // T5：摄取管线旧路径转 redirect 采集任务页（原批7 指设置域工作流 tab）
        path: "pipelines",
        meta: { title: "采集任务", requiresAuth: true },
        redirect: "/ontology/ingestion-tasks",
      },
      {
        path: "pipelines/new",
        meta: { title: "新建采集任务", requiresAuth: true },
        redirect: "/ontology/connections?type=pipelines",
      },
      {
        // 任务中心（C10-B1）：协作任务/审批（菜单 ontology.tasks，权限 ontology:task:read）
        path: "tasks",
        name: "OntologyTasks",
        component: () => import("@/ontology/pages/collaboration/TasksPage.vue"),
        meta: {
          title: "任务",
          icon: "list-checks",
          requiresAuth: true,
          permissions: ["ontology:task:read"],
        },
      },
      {
        path: "custom-properties",
        meta: { title: "自定义属性", requiresAuth: true },
        redirect: "/ontology/custom-properties/table",
      },
      {
        // 双中心批 H2：推理与合规合并页退役（读时推理收编 console/rules，质量合规拆 console/quality）
        path: "rule-inference",
        name: "OntologyRuleInferenceRedirect",
        meta: {
          title: "推理与合规",
          requiresAuth: true,
        },
        redirect: "/ontology/console/rules",
      },
      {
        path: "tables/new",
        meta: { title: "新建表", requiresAuth: true },
        redirect: "/ontology/custom-properties/table",
      },
      {
        // D3 降级：通用资产登记向导随批7删除——Explore 登记入口由 AssetManager 编辑弹窗承担
        path: "assets/new",
        meta: { title: "登记资产", requiresAuth: true },
        redirect: "/ontology/explore",
      },
      {
        // D7 双轨收口：旧表详情路由 redirect 通用实体路由（兼容存量书签/入口）
        path: "tables/:fqn",
        meta: { title: "表详情", requiresAuth: true },
        redirect: (to) =>
          `/ontology/entities/table/${encodeURIComponent(String(to.params.fqn ?? ""))}`,
      },
      {
        path: "entities/:entityType/:fqn",
        name: "OntologyEntityDetail",
        component: () => import("@/ontology/pages/entity/EntityDetailPage.vue"),
        meta: { title: "实体详情", requiresAuth: true },
        beforeEnter: guardEntityDetailRead,
      },
      {
        path: "queries/:fqn/view",
        name: "OntologyQueryFullScreen",
        component: () => import("@/ontology/pages/entity/QueryFullScreenPage.vue"),
        meta: { title: "查询全屏视图", requiresAuth: true },
      },
      {
        path: "entities/:entityType/:fqn/versions/:version",
        name: "OntologyEntityVersionDiff",
        component: () => import("@/ontology/pages/entity/EntityVersionDiffPage.vue"),
        meta: { title: "版本对比", requiresAuth: true },
        beforeEnter: guardEntityDetailRead,
      },
    ],
  },
  {
    // 应用详情布局改造批 A2：standalone 独立框架页（不嵌 AdminLayout），
    // 本体中心二级菜单收编进 ApplicationDetailLayout 侧栏（对齐 document 文档库详情先例）
    path: "/ontology/console/applications/:name",
    name: "OntologyConsoleApplicationRoot",
    component: () => import("@/ontology/pages/OntologyModuleLayout.vue"),
    meta: { requiresAuth: true, standalone: true },
    beforeEnter: guardOmUserInit,
    children: [
      {
        path: "",
        name: "OntologyConsoleApplicationDetail",
        component: () =>
          import("@/ontology/pages/console/applications/[name]/ApplicationDetailLayout.vue"),
        redirect: (to) => `${to.path}/dashboard`,
        meta: { title: "本体应用详情", requiresAuth: true },
        children: [
          {
            path: "dashboard",
            name: "OntologyConsoleApplicationDashboard",
            component: () => import("@/ontology/pages/console/applications/[name]/index.vue"),
            meta: { title: "总览", requiresAuth: true },
          },
          {
            path: "modeling",
            name: "OntologyConsoleModeling",
            component: () => import("@/ontology/pages/console/modeling.vue"),
            meta: { title: "可视化建模", permissions: ["ontology:model:read"], requiresAuth: true },
          },
          {
            path: "concepts",
            name: "OntologyConsoleConcepts",
            component: () => import("@/ontology/pages/console/concepts.vue"),
            meta: { title: "SKOS 概念", permissions: ["ontology:skos:read"], requiresAuth: true },
          },
          {
            path: "mappings",
            name: "OntologyConsoleMappings",
            component: () => import("@/ontology/pages/console/mappings.vue"),
            meta: {
              title: "映射与推荐",
              permissions: ["ontology:mapping:read"],
              requiresAuth: true,
            },
          },
          {
            path: "individuals",
            name: "OntologyConsoleIndividuals",
            component: () => import("@/ontology/pages/console/individuals.vue"),
            meta: {
              title: "实例工厂",
              permissions: ["ontology:individual:read"],
              requiresAuth: true,
            },
          },
          {
            path: "rules",
            name: "OntologyConsoleRules",
            component: () => import("@/ontology/pages/console/rules.vue"),
            meta: { title: "规则与推理", permissions: ["ontology:rule:read"], requiresAuth: true },
          },
          {
            path: "quality",
            name: "OntologyConsoleQuality",
            component: () => import("@/ontology/pages/console/quality.vue"),
            meta: {
              title: "质量与合规",
              permissions: ["ontology:compliance:read"],
              requiresAuth: true,
            },
          },
          {
            path: "jobs",
            name: "OntologyConsoleJobs",
            component: () => import("@/ontology/pages/console/jobs.vue"),
            meta: { title: "异步任务中心", permissions: ["ontology:job:read"], requiresAuth: true },
          },
          {
            path: "competency-questions",
            name: "OntologyConsoleCompetencyQuestions",
            component: () => import("@/ontology/pages/console/competency-questions.vue"),
            meta: { title: "能力问题 · CQ", permissions: ["ontology:cq:read"], requiresAuth: true },
          },
          {
            path: "releases",
            name: "OntologyConsoleReleases",
            component: () => import("@/ontology/pages/console/releases.vue"),
            meta: { title: "版本发布", permissions: ["ontology:release:read"], requiresAuth: true },
          },
          {
            path: "semantic",
            name: "OntologyConsoleSemantic",
            component: () => import("@/ontology/pages/console/semantic.vue"),
            meta: { title: "语义服务", permissions: ["ontology:query:read"], requiresAuth: true },
          },
        ],
      },
    ],
  },
];
