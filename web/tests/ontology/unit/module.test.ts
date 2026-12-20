/**
 * ontology 模块骨架单元测试（P0 任务 1.12）
 */

import { createPinia, setActivePinia } from "pinia";
import { describe, expect, it } from "vitest";

import ontologyModule from "@/ontology";
import {
  applicationDetailGroups,
  applicationDetailRootItem,
} from "@/ontology/pages/console/applications/[name]/application-detail-menu";
import { ontologyRoutes } from "@/ontology/router";

describe("ontology 模块描述符", () => {
  it("导出 ModuleDescriptor 基本字段", () => {
    expect(ontologyModule.name).toBe("ontology");
    expect(ontologyModule.version).toBe("0.1.0");
    expect(typeof ontologyModule.getRoutes).toBe("function");
  });

  it("getRoutes 返回模块路由", () => {
    expect(ontologyModule.getRoutes()).toBe(ontologyRoutes);
  });
});

describe("ontology 模块路由", () => {
  it("以 ontology 根路由挂载，详情为 standalone 顶级路由", () => {
    expect(ontologyRoutes).toHaveLength(2);
    expect(ontologyRoutes[0].path).toBe("ontology");
    expect(ontologyRoutes[0].name).toBe("OntologyRoot");
    // 应用详情布局改造批 A2：详情布局 standalone 独立框架页（不嵌 AdminLayout）
    expect(ontologyRoutes[1].path).toBe("/ontology/console/applications/:name");
    expect(ontologyRoutes[1].meta?.standalone).toBe(true);
  });

  it("包含治理核心与目录 spine 子页面", () => {
    const children = ontologyRoutes[0].children ?? [];
    const paths = children.map((child) => child.path);
    expect(paths).toEqual([
      "console",
      "explore",
      "glossaries",
      "governance/glossary",
      "governance/glossary/:fqn(.*)",
      "governance/categories",
      "governance/categories/:fqn(.*)",
      "governance/metrics",
      "governance/metrics/:fqn(.*)",
      "classifications",
      "metrics",
      "data-marketplace/domains",
      "data-marketplace/domains/:fqn(.*)",
      "data-marketplace/data-product",
      "data-marketplace/data-product/:fqn(.*)",
      "domains",
      "settings",
      "connections",
      "settings/service/:tab",
      "settings/service/:tab/:fqn(.*)",
      "settings/notifications/alerts",
      "settings/notifications/alerts/:alert_id",
      "settings/governance/glossary-term-relations",
      "settings/custom-properties/:page_key",
      "custom-properties/:page_key",
      "model-import",
      "services",
      "services/new",
      "lineage",
      "my-data",
      "overview",
      "database/:fqn(.*)",
      "database-schema/:fqn(.*)",
      "database-table/:fqn(.*)",
      "pipelines/:fqn(.*)",
      "topics/:fqn(.*)",
      "dashboards/:fqn(.*)",
      "mlmodels/:fqn(.*)",
      "containers/:fqn(.*)",
      "search-indexes/:fqn(.*)",
      "api-collection/:fqn(.*)",
      "graph",
      "governance/ontology",
      "observability/data-quality",
      "observability/incident-manager",
      "observability/alerts",
      "observability/alerts/:alert_id",
      "observability/test-library",
      "quality",
      "incidents",
      "alerts",
      "test-definitions",
      "data-insights",
      "data-insights/data-assets",
      "data-insights/app-analytics",
      "data-insights/kpi",
      "insights",
      "notification-templates",
      "kpis",
      "ingestion-tasks",
      "pipelines",
      "pipelines/new",
      "tasks",
      "custom-properties",
      "rule-inference",
      "tables/new",
      "assets/new",
      "tables/:fqn",
      "entities/:entityType/:fqn",
      "queries/:fqn/view",
      "entities/:entityType/:fqn/versions/:version",
    ]);
  });

  it("子路由均要求认证并带标题", () => {
    const children = ontologyRoutes[0].children ?? [];
    for (const child of children) {
      expect(child.meta?.requiresAuth).toBe(true);
      expect(child.meta?.title).toBeTruthy();
    }
  });

  it("路由路径与后端菜单 path 一致", () => {
    // 后端 module.py 菜单（元数据单中心三级 IA，2026-11-02 去壳定稿）；
    // 本体应用叶已迁资源中心「本体库」（document.ontology-library），
    // /ontology/console/applications 路由保留但不再属于本模块菜单；
    // redirect 项仍在路由表供旧路径回溯
    const expected = [
      // 单中心 IA 叶 path（module.py get_module_definition；组节点 path 空串不入列）
      "/ontology/my-data",
      "/ontology/explore",
      "/ontology/lineage",
      "/ontology/ingestion-tasks",
      "/ontology/data-insights",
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
      "/ontology/custom-properties/table",
    ];
    const children = ontologyRoutes[0].children ?? [];
    // console 域为两层嵌套（console → 子页），扁平化两层并拼接父前缀后匹配
    const flattened = children.flatMap((child) =>
      child.children
        ? child.children.map((sub) => ({ ...sub, path: `${child.path}/${sub.path}` }))
        : [child]
    );
    // 菜单 path 可命中参数路由的具体取值（如 settings/service/databases 命中
    // settings/service/:tab）——按段匹配：":" 前缀段通配任意单段；redirect 不算命中
    const realRoutes = flattened.filter((child) => !child.redirect);
    const matchesRoute = (menuPath: string): boolean => {
      const segs = menuPath.replace(/^\/ontology\//, "").split("/");
      return realRoutes.some((child) => {
        const routeSegs = child.path.split("/");
        if (routeSegs.length !== segs.length) return false;
        return routeSegs.every((seg, i) => seg.startsWith(":") || seg === segs[i]);
      });
    };
    // 「每个菜单 path 都有对应路由」
    for (const path of expected) {
      expect(matchesRoute(path), `菜单 path ${path} 须有对应路由`).toBe(true);
    }
    // 本体库入口路由仍存在（菜单归资源中心，页面留在本模块）
    expect(matchesRoute("/ontology/console/applications")).toBe(true);
  });

  it("应用详情布局批 A2：详情子路由与旧平铺 redirect", () => {
    setActivePinia(createPinia());
    const detail = ontologyRoutes[1].children?.[0];
    expect(detail?.path).toBe("");
    expect(detail?.redirect).toBeDefined();
    const subPaths = (detail?.children ?? []).map((child) => child.path);
    expect(subPaths).toEqual([
      "dashboard",
      "modeling",
      "concepts",
      "mappings",
      "individuals",
      "rules",
      "quality",
      "jobs",
      "competency-questions",
      "releases",
      "semantic",
    ]);
    expect(detail?.children?.find((child) => child.path === "modeling")?.meta?.permissions).toEqual(
      ["ontology:model:read"]
    );
    const consoleChildren =
      (ontologyRoutes[0].children ?? []).find((child) => child.path === "console")?.children ?? [];
    const libraryRoute = consoleChildren.find((child) => child.path === "library");
    expect(typeof libraryRoute?.redirect).toBe("function");
    const redirect = libraryRoute?.redirect as (to: { query?: Record<string, unknown> }) => unknown;
    expect(redirect({ query: {} })).toEqual({
      path: "/ontology/console/applications/default/dashboard",
      query: {},
      hash: undefined,
    });
  });

  it("应用详情布局批 B2：侧栏菜单与详情子路由及权限码一致", () => {
    const detail = ontologyRoutes[1].children?.[0];
    const subRoutes = new Map((detail?.children ?? []).map((child) => [child.path, child]));
    const sidebarItems = [
      applicationDetailRootItem,
      ...applicationDetailGroups.flatMap((group) => group.items),
    ];
    for (const item of sidebarItems) {
      const route = subRoutes.get(item.path);
      expect(route, `侧栏项 ${item.path} 须有对应子路由`).toBeDefined();
      if (item.permission) {
        expect(route?.meta?.permissions, `侧栏项 ${item.path} 权限码须与路由一致`).toEqual([
          item.permission,
        ]);
      } else {
        expect(route?.meta?.permissions, `无权限项 ${item.path} 路由不应挂权限码`).toBeUndefined();
      }
    }
    // 侧栏不超发：子路由均被侧栏覆盖
    expect(subRoutes.size).toBe(sidebarItems.length);
  });

  it("T7 通知设置退役路径 redirect 订阅通知页通知设置 Tab", () => {
    const children = ontologyRoutes[0].children ?? [];
    const notificationsRoute = children.find(
      (child) => child.path === "settings/notifications/alerts"
    );
    expect(notificationsRoute?.redirect).toBe("/ontology/observability/alerts?tab=notifications");
    const detailRoute = children.find(
      (child) => child.path === "settings/notifications/alerts/:alert_id"
    );
    const redirect = detailRoute?.redirect as (to: { params: Record<string, string> }) => string;
    expect(redirect({ params: { alert_id: "nightly.notify" } })).toBe(
      "/ontology/observability/alerts/nightly.notify"
    );
  });

  it("T7 页面标题随菜单名更新（订阅通知/质量问题/任务）", () => {
    const children = ontologyRoutes[0].children ?? [];
    const byPath = (path: string) => children.find((child) => child.path === path);
    expect(byPath("observability/alerts")?.meta?.title).toBe("订阅通知");
    expect(byPath("observability/incident-manager")?.meta?.title).toBe("质量问题");
    expect(byPath("tasks")?.meta?.title).toBe("任务");
  });

  it("T8 本体工作台页面标题随菜单名更新（本体建模/推理与合规）", () => {
    const children = ontologyRoutes[0].children ?? [];
    const byPath = (path: string) => children.find((child) => child.path === path);
    expect(byPath("governance/ontology")?.meta?.title).toBe("本体建模");
    expect(byPath("rule-inference")?.meta?.title).toBe("推理与合规");
  });

  it("T2 退役路径 redirect 业务术语页（关系类型改抽屉按钮触发）", () => {
    const children = ontologyRoutes[0].children ?? [];
    const termRelationsRoute = children.find(
      (child) => child.path === "settings/governance/glossary-term-relations"
    );
    expect(termRelationsRoute?.redirect).toBe("/ontology/governance/glossary");
    const modelImportRoute = children.find((child) => child.path === "model-import");
    expect(modelImportRoute?.redirect).toBe("/ontology/governance/glossary");
  });

  it("T3/批H2：data-insights/kpi 恢复真页，kpis 旧路径 redirect 业务指标页", () => {
    const children = ontologyRoutes[0].children ?? [];
    const kpiRoute = children.find((child) => child.path === "data-insights/kpi");
    expect(kpiRoute?.redirect).toBeUndefined();
    expect(kpiRoute?.name).toBe("OmDataInsightsKpi");
    const kpisRoute = children.find((child) => child.path === "kpis");
    expect(kpisRoute?.redirect).toBe("/ontology/governance/metrics?tab=kpis");
  });

  it("T9/批H2：overview 退役 redirect 我的数据，洞察四页恢复真页", () => {
    const children = ontologyRoutes[0].children ?? [];
    const byPath = (path: string) => children.find((child) => child.path === path);
    expect(byPath("overview")?.redirect).toBe("/ontology/my-data");
    for (const path of [
      "data-insights",
      "data-insights/data-assets",
      "data-insights/app-analytics",
    ]) {
      expect(byPath(path)?.redirect).toBeUndefined();
    }
    expect(byPath("insights")?.redirect).toBe("/ontology/data-insights");
  });

  it("T5 采集任务聚合页挂载，摄取管线旧路径 redirect", () => {
    const children = ontologyRoutes[0].children ?? [];
    const ingestionTasksRoute = children.find((child) => child.path === "ingestion-tasks");
    expect(ingestionTasksRoute?.name).toBe("OmIngestionTasks");
    expect(ingestionTasksRoute?.meta?.title).toBe("采集任务");
    const pipelinesRoute = children.find((child) => child.path === "pipelines");
    expect(pipelinesRoute?.redirect).toBe("/ontology/ingestion-tasks");
  });

  it("T6/批H2：测试库恢复独立页，质量定义库旧路径 redirect 回真页", () => {
    const children = ontologyRoutes[0].children ?? [];
    const testLibraryRoute = children.find((child) => child.path === "observability/test-library");
    expect(testLibraryRoute?.redirect).toBeUndefined();
    expect(testLibraryRoute?.name).toBe("OmTestLibrary");
    const testDefinitionsRoute = children.find((child) => child.path === "test-definitions");
    expect(testDefinitionsRoute?.redirect).toBe("/ontology/observability/test-library");
  });

  it("任务中心路由（C10-B1）要求 ontology:task:read 权限", () => {
    const children = ontologyRoutes[0].children ?? [];
    const tasksRoute = children.find((child) => child.path === "tasks");
    expect(tasksRoute?.name).toBe("OntologyTasks");
    expect(tasksRoute?.meta?.permissions).toEqual(["ontology:task:read"]);
  });

  it("自定义属性管理页直达叶化（配置中心退役 redirect 保书签）", () => {
    const children = ontologyRoutes[0].children ?? [];
    const route = children.find((child) => child.path === "custom-properties");
    expect(route?.redirect).toBe("/ontology/custom-properties/table");
    const legacyRoute = children.find(
      (child) => child.path === "settings/custom-properties/:page_key"
    );
    expect(legacyRoute?.redirect).toBeDefined();
    const directRoute = children.find((child) => child.path === "custom-properties/:page_key");
    expect(directRoute?.name).toBe("OmCustomProperties");
  });

  it("配置中心退役：首页 redirect 自定义属性，服务列表 redirect 连接库", () => {
    const children = ontologyRoutes[0].children ?? [];
    const settingsRoute = children.find((child) => child.path === "settings");
    expect(settingsRoute?.redirect).toBe("/ontology/custom-properties/table");
    const serviceRoute = children.find((child) => child.path === "settings/service/:tab");
    const redirect = serviceRoute?.redirect as (to: { params: Record<string, string> }) => string;
    expect(redirect({ params: { tab: "databases" } })).toBe("/ontology/connections?type=databases");
    const connectionsRoute = children.find((child) => child.path === "connections");
    expect(connectionsRoute?.name).toBe("OmConnections");
    expect(connectionsRoute?.meta?.title).toBe("连接库");
  });

  it("批H2：规则推理旧路径 redirect console/rules（读时推理收编）", () => {
    const children = ontologyRoutes[0].children ?? [];
    const route = children.find((child) => child.path === "rule-inference");
    expect(route?.name).toBe("OntologyRuleInferenceRedirect");
    expect(route?.redirect).toBe("/ontology/console/rules");
    const consoleRules = children.find((child) => child.path === "console");
    expect(consoleRules).toBeTruthy();
  });
});
