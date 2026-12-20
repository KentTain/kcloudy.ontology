/**
 * 通用实体详情模板页单元测试（P2 任务 6.4）
 * 五 tab 装配 / 概览字段 / 空态不泄露 / 双轨 table 不进注册表 / 路由权限守卫
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@/ontology/api/catalog/social", () => ({
  listFollowers: vi.fn(async () => []),
  addFollower: vi.fn(),
  removeFollower: vi.fn(),
  voteEntity: vi.fn(),
}));

vi.mock("@/ontology/api/collaboration/announcements", async (importOriginal) => {
  const original =
    await importOriginal<typeof import("@/ontology/api/collaboration/announcements")>();
  return {
    ...original,
    listAnnouncements: vi.fn(async () => []),
    createAnnouncement: vi.fn(),
    deleteAnnouncement: vi.fn(),
  };
});

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  getEntityByName: vi.fn(),
  listEntityVersions: vi.fn(),
  getEntityVersion: vi.fn(),
  patchEntityByName: vi.fn(),
  listEntities: vi.fn(async () => []),
}));

// C14 术语面板（TermsPanel 懒加载进 terms tab）取数桩：其余导出保持原实现
vi.mock("@/ontology/api/catalog/rdf-search", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/ontology/api/catalog/rdf-search")>();
  return {
    ...original,
    termSuggestions: vi.fn(async () => ({ data: [], total: 0, vectorReady: true })),
  };
});

vi.mock("@/ontology/api/governance/glossary", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/ontology/api/governance/glossary")>();
  return {
    ...original,
    listGlossaries: vi.fn(async () => []),
  };
});

vi.mock("@/ontology/api/catalog/pipeline", () => ({
  listIngestionPipelines: vi.fn(async () => []),
  listConnectors: vi.fn(async () => []),
  getPipelineMetrics: vi.fn(),
  getPipelineExecutionTrend: vi.fn(),
  listPipelineStatus: vi.fn(),
}));

vi.mock("@/ontology/api/quality/quality", () => ({
  listTestCases: vi.fn(async () => []),
  listTestSuites: vi.fn(async () => []),
  getLatestTestCaseResult: vi.fn(async () => ({ result: null })),
}));

vi.mock("@/ontology/api/shared/entityDataPlane", () => ({
  SAMPLE_DATA_COLLECTIONS: ["tables", "topics", "containers", "searchIndexes"],
  PROFILER_CONFIG_SECTION: {
    table: "tableProfilerConfig",
    databaseSchema: "databaseSchemaProfilerConfig",
  },
  getSampleData: vi.fn(async () => ({})),
  putSampleData: vi.fn(),
  deleteSampleData: vi.fn(),
  getProfilerConfig: vi.fn(async () => null),
  putProfilerConfig: vi.fn(),
  deleteProfilerConfig: vi.fn(),
  getLatestTableProfile: vi.fn(async () => null),
  listTableProfiles: vi.fn(async () => []),
  listColumnProfiles: vi.fn(async () => []),
  putTableJoins: vi.fn(),
  putTableCustomMetric: vi.fn(),
  deleteTableCustomMetric: vi.fn(),
  getPipelineObservability: vi.fn(async () => []),
  listQueries: vi.fn(async () => []),
  addQueryUsage: vi.fn(),
  removeQueryUsage: vi.fn(),
  listChangeEvents: vi.fn(async () => []),
}));

import { useUserStore } from "@/framework/stores";
import { termSuggestions } from "@/ontology/api/catalog/rdf-search";
import {
  addFollower,
  listFollowers,
  removeFollower,
  voteEntity,
} from "@/ontology/api/catalog/social";
import { listAnnouncements } from "@/ontology/api/collaboration/announcements";
import { listGlossaries } from "@/ontology/api/governance/glossary";
import { listTestCases } from "@/ontology/api/quality/quality";
import { getLatestTableProfile } from "@/ontology/api/shared/entityDataPlane";
import { getEntityByName, listEntityVersions } from "@/ontology/api/shared/entityEngine";
import EntityDetailPage from "@/ontology/pages/entity/EntityDetailPage.vue";
import EntityVersionDiffPage from "@/ontology/pages/entity/EntityVersionDiffPage.vue";
import { ontologyRoutes } from "@/ontology/router";

// 详情页 8 个数据面/横切 tab 是 defineAsyncComponent 懒加载：动态 chunk 在
// 测试运行期才转换，flushPromises 刷不齐真实时间导致挂载竞态。静态预加载
// 让 chunk 进 collect 阶段模块缓存，动态 import 退化为微任务级 resolve。
import "@/ontology/components/detail/EntitySampleDataTab.vue";
import "@/ontology/components/detail/EntityProfilerTab.vue";
import "@/ontology/components/detail/EntityQueriesTab.vue";
import "@/ontology/components/detail/EntityJoinsTab.vue";
import "@/ontology/components/detail/EntityCustomMetricTab.vue";
import "@/ontology/components/detail/EntityActivityFeedTab.vue";
import "@/ontology/components/detail/EntityCustomPropertiesTab.vue";
import "@/ontology/components/detail/EntityObservabilityTab.vue";
import "@/ontology/components/detail/EntityConnectionTab.vue";
import "@/ontology/components/detail/EntityAssetsTab.vue";
import "@/ontology/components/detail/EntityIngestionTab.vue";
import "@/ontology/components/detail/EntityInsightsTab.vue";
import "@/ontology/components/detail/EntityColumnsTab.vue";
import "@/ontology/components/detail/EntityVersionsTimeline.vue";
import "@/ontology/components/detail/TermsPanel.vue";

const entityFixture = {
  id: "e1",
  name: "orders_topic",
  fullyQualifiedName: "kafka.prod.orders",
  displayName: "订单主题",
  description: "Kafka 订单主题",
  version: 2,
  serviceType: "Kafka",
  owner: { id: "u1", type: "user", name: "张三" },
  tags: [{ tagFQN: "PII.Sensitive" }],
};

const versionsFixture = [
  {
    entityId: "e1",
    name: "orders_topic",
    fullyQualifiedName: "kafka.prod.orders",
    version: 1,
  },
  {
    entityId: "e1",
    name: "orders_topic",
    fullyQualifiedName: "kafka.prod.orders",
    version: 2,
  },
];

function mountDetail(
  entityType: string,
  fqn = "kafka.prod.orders",
  stubs: Record<string, unknown> = {}
) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: "/ontology/entities/:entityType/:fqn",
        component: EntityDetailPage,
      },
      {
        path: "/ontology/entities/:entityType/:fqn/versions/:version",
        component: EntityVersionDiffPage,
      },
    ],
  });
  router.push(`/ontology/entities/${entityType}/${encodeURIComponent(fqn)}`);
  return router.isReady().then(() =>
    mount(EntityDetailPage, {
      global: {
        plugins: [router, createPinia()],
        stubs: stubs as never,
        renderStubDefaultSlot: true,
      },
    })
  );
}

/** reka-ui Tabs 内容切换在 VTU 下不可靠，整组 stub 让全部 TabsContent 渲染以断言装配 */
const tabsPassthroughStubs = {
  Tabs: true,
  TabsList: true,
  TabsTrigger: true,
  TabsContent: true,
};

describe("EntityDetailPage 通用实体详情页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getEntityByName).mockResolvedValue(entityFixture as never);
    vi.mocked(listEntityVersions).mockResolvedValue(versionsFixture as never);
    vi.mocked(listTestCases).mockResolvedValue([]);
    vi.mocked(getLatestTableProfile).mockResolvedValue(null as never);
  });

  it("渲染标题、类型徽章与 FQN 面包屑", async () => {
    const wrapper = await mountDetail("topic");
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="page-title"]').text()).toContain("订单主题");
    expect(wrapper.text()).toContain("主题");
    const breadcrumb = wrapper.find('[data-testid="fqn-breadcrumb"]').text();
    expect(breadcrumb).toContain("kafka");
    expect(breadcrumb).toContain("orders");
  });

  it("装配五类 tab 触发器（概览/标签/术语/血缘/版本）", async () => {
    const wrapper = await mountDetail("topic");
    await flushPromises();
    await flushPromises();
    const text = wrapper.text();
    for (const label of ["概览", "标签", "术语", "血缘", "版本"]) {
      expect(text).toContain(label);
    }
  });

  it("概览含核心列与标量 payload 字段，责任人单独渲染", async () => {
    const wrapper = await mountDetail("topic");
    await flushPromises();
    await flushPromises();
    const overview = wrapper.find('[data-testid="entity-overview"]').text();
    expect(overview).toContain("订单主题");
    expect(overview).toContain("张三");
    expect(overview).toContain("Kafka");
    expect(overview).toContain("全限定名");
    expect(overview).toContain("kafka.prod.orders");
  });

  it("标签 tab 装配标签徽章", async () => {
    const wrapper = await mountDetail("topic", "kafka.prod.orders", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="entity-tags"]').text()).toContain("PII.Sensitive");
  });

  it("术语 tab 装配 TermsPanel：推荐候选可见，PII 分类标签不入已绑区（C14 6.3）", async () => {
    vi.mocked(listGlossaries).mockResolvedValue([
      { id: "g1", name: "gls", fullyQualifiedName: "gls" },
    ] as never);
    vi.mocked(termSuggestions).mockResolvedValue({
      data: [
        {
          id: "t9",
          name: "订单",
          fullyQualifiedName: "gls.订单",
          displayName: "订单",
          description: "订单术语",
          score: 0.9,
          reasons: ["语义相似"],
        },
      ],
      total: 1,
      vectorReady: true,
    } as never);
    const wrapper = await mountDetail("topic", "kafka.prod.orders", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();
    expect(termSuggestions).toHaveBeenCalledWith("topic", "e1");
    expect(wrapper.find('[data-testid="terms-suggestion-gls.订单"]').exists()).toBe(true);
    // entityFixture 的 PII.Sensitive 首段非术语表名 → 已绑区空态
    expect(wrapper.find('[data-testid="terms-bound"]').text()).toContain("暂无绑定术语");
  });

  it("版本 tab 装配版本列表与对比入口", async () => {
    const wrapper = await mountDetail("topic", "kafka.prod.orders", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();
    const versions = wrapper.find('[data-testid="entity-versions"]').text();
    expect(versions).toContain("v2");
    expect(versions).toContain("v1");
    expect(versions).toContain("查看差异");
    expect(listEntityVersions).toHaveBeenCalledWith("topics", "e1");
  });

  it("实体加载失败时统一空态，不泄露原因", async () => {
    vi.mocked(getEntityByName).mockRejectedValue(new Error("404"));
    const wrapper = await mountDetail("topic");
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="entity-missing"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("实体不存在或暂无访问权限");
  });

  it("table 双轨收口：走通用注册表加载（C2 4.1/4.2）", async () => {
    vi.mocked(getEntityByName).mockResolvedValue({
      ...entityFixture,
      name: "orders",
      fullyQualifiedName: "pg.crm.public.orders",
      columns: [{ name: "id", dataType: "BIGINT" }],
    } as never);
    const wrapper = await mountDetail("table", "pg.crm.public.orders", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();

    // E2E 2026-09-30：详情读取请求展开重关联字段（owner/tags 等 HEAVY_FIELDS）
    expect(getEntityByName).toHaveBeenCalledWith(
      "tables",
      "pg.crm.public.orders",
      "owner,tags,followers,experts,reviewers,extension,usageSummary,profile"
    );
    expect(wrapper.find('[data-testid="page-title"]').text()).toContain("订单主题");
    expect(wrapper.find('[data-testid="columns-tab"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("BIGINT");
  });

  it("横切门控：topic 渲染自定义属性 tab，不渲染 observability 且不发起聚合请求（C2 2.3）", async () => {
    const wrapper = await mountDetail("topic", "kafka.prod.orders", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();
    expect(wrapper.text()).toContain("自定义属性");
    expect(wrapper.find('[data-testid="observability-tab"]').exists()).toBe(false);
    expect(listTestCases).not.toHaveBeenCalled();
    expect(getLatestTableProfile).not.toHaveBeenCalled();
  });

  it("observability：databaseSchema 渲染画像/质量/运行三卡片，聚合既有端点（C2 2.3）", async () => {
    vi.mocked(listTestCases).mockResolvedValue([
      {
        id: "c1",
        name: "row_count",
        fullyQualifiedName: "suite.row_count",
        entityLink: "<#E::table::pg.prod.orders>",
      },
    ]);
    vi.mocked(getLatestTableProfile).mockResolvedValue({
      profiledAt: "2026-09-27T10:00:00Z",
      rowCount: 42,
    });
    const wrapper = await mountDetail("databaseSchema", "pg.prod", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="observability-profile-card"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="observability-quality-card"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="observability-pipeline-card"]').exists()).toBe(true);
    const quality = wrapper.find('[data-testid="observability-quality-card"]').text();
    expect(quality).toContain("row_count");
  });

  it("observability 空态：无画像/质量/运行数据时展示空态引导（C2 2.3）", async () => {
    const wrapper = await mountDetail("databaseSchema", "pg.prod", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="observability-empty"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("暂无画像、质量或采集任务运行数据");
  });
});

describe("服务详情系四 tab（C2 3.6）", () => {
  const serviceFixture = {
    id: "s1",
    name: "pg.prod",
    fullyQualifiedName: "pg.prod",
    displayName: "生产 Postgres",
    version: 1,
    serviceType: "Postgres",
    connection: { config: { host: "db.internal", password: "super-secret" } },
  };

  it("databaseService 装配四服务 tab，连接配置掩码不出现明文凭证", async () => {
    vi.mocked(getEntityByName).mockResolvedValue(serviceFixture as never);
    const wrapper = await mountDetail("databaseService", "pg.prod", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();

    const text = wrapper.text();
    for (const label of ["连接配置", "资产", "采集任务", "洞察"]) {
      expect(text).toContain(label);
    }
    const connection = wrapper.find('[data-testid="connection-tab"]');
    expect(connection.exists()).toBe(true);
    expect(connection.text()).toContain("******");
    expect(text).not.toContain("super-secret");
  });

  it("资产/摄取管线/洞察 tab 无数据时空态", async () => {
    vi.mocked(getEntityByName).mockResolvedValue(serviceFixture as never);
    const wrapper = await mountDetail("databaseService", "pg.prod", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();
    await flushPromises();

    expect(wrapper.find('[data-testid="assets-empty"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="ingestion-empty"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="insights-empty"]').exists()).toBe(true);
  });

  it("非服务类型不渲染四服务 tab", async () => {
    const wrapper = await mountDetail("topic", "kafka.prod.orders", tabsPassthroughStubs);
    await flushPromises();
    await flushPromises();

    for (const id of ["connection-tab", "assets-tab", "ingestion-tab", "insights-tab"]) {
      expect(wrapper.find(`[data-testid="${id}"]`).exists()).toBe(false);
    }
  });
});

describe("社交能力：关注与投票（C9 A3）", () => {
  function mountSocial() {
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: ["ontology:topic:read", "ontology:topic:write"],
    });
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/ontology/entities/:entityType/:fqn", component: EntityDetailPage }],
    });
    router.push("/ontology/entities/topic/kafka.prod.orders");
    return router.isReady().then(() => mount(EntityDetailPage, { global: { plugins: [router] } }));
  }

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getEntityByName).mockResolvedValue(entityFixture as never);
    vi.mocked(listEntityVersions).mockResolvedValue(versionsFixture as never);
    vi.mocked(listFollowers).mockResolvedValue([]);
  });

  it("未关注时展示「关注」，点击调 addFollower", async () => {
    vi.mocked(addFollower).mockResolvedValue({} as never);
    const wrapper = await mountSocial();
    await flushPromises();
    await flushPromises();

    const followButton = wrapper.find('[data-testid="follow-button"]');
    expect(followButton.exists()).toBe(true);
    await followButton.trigger("click");
    await flushPromises();
    expect(addFollower).toHaveBeenCalledWith("topics", "e1", "u1");
  });

  it("已关注时展示「取消关注」，点击调 removeFollower", async () => {
    vi.mocked(listFollowers).mockResolvedValue([{ id: "u1", type: "user" }]);
    vi.mocked(removeFollower).mockResolvedValue({} as never);
    const wrapper = await mountSocial();
    await flushPromises();
    await flushPromises();

    expect(wrapper.find('[data-testid="unfollow-button"]').exists()).toBe(true);
    await wrapper.find('[data-testid="unfollow-button"]').trigger("click");
    await flushPromises();
    expect(removeFollower).toHaveBeenCalledWith("topics", "e1", "u1");
  });

  it("投票按当前用户方向计算：同向再点取消", async () => {
    vi.mocked(getEntityByName).mockResolvedValue({
      ...entityFixture,
      votes: { upVotes: 1, downVotes: 0, voters: [{ id: "u1", direction: "up" }] },
    } as never);
    vi.mocked(voteEntity).mockResolvedValue({} as never);
    const wrapper = await mountSocial();
    await flushPromises();
    await flushPromises();

    await wrapper.find('[data-testid="vote-up-button"]').trigger("click");
    await flushPromises();
    expect(voteEntity).toHaveBeenLastCalledWith("topics", "e1", "unVoted");
  });

  it("无票时点反对投 down 并刷新实体取回票数", async () => {
    vi.mocked(voteEntity).mockResolvedValue({} as never);
    const wrapper = await mountSocial();
    await flushPromises();
    await flushPromises();

    await wrapper.find('[data-testid="vote-down-button"]').trigger("click");
    await flushPromises();
    expect(voteEntity).toHaveBeenLastCalledWith("topics", "e1", "down");
    expect(getEntityByName).toHaveBeenCalledTimes(2); // 初始 + 投票后刷新
  });
});

describe("公告横幅与发布（C10 余项 B1 尾巴，组 3）", () => {
  function mountWithAnnouncements(permissions: string[]) {
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions,
    });
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/ontology/entities/:entityType/:fqn", component: EntityDetailPage }],
    });
    router.push("/ontology/entities/topic/kafka.prod.orders");
    return router.isReady().then(() => mount(EntityDetailPage, { global: { plugins: [router] } }));
  }

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getEntityByName).mockResolvedValue(entityFixture as never);
    vi.mocked(listEntityVersions).mockResolvedValue(versionsFixture as never);
    vi.mocked(listAnnouncements).mockResolvedValue([]);
  });

  it("拉取 active 公告：有数据渲染横幅，无数据不渲染容器", async () => {
    vi.mocked(listAnnouncements).mockResolvedValue([
      {
        id: "ann-1",
        name: "maintenance",
        displayName: "维护公告",
        description: "今晚停机",
        entityLink: "<#E::topic::kafka.prod.orders>",
        entityType: "topic",
        entityId: "e1",
        startTime: 1,
        endTime: 2,
        status: "Active",
        createdBy: "u2",
      },
    ]);
    const wrapper = await mountWithAnnouncements(["ontology:topic:read"]);
    await flushPromises();
    await flushPromises();
    expect(listAnnouncements).toHaveBeenCalledWith({
      entityLink: "<#E::topic::kafka.prod.orders>",
      active: true,
    });
    const banner = wrapper.find('[data-testid="announcement-banner"]');
    expect(banner.exists()).toBe(true);
    expect(banner.text()).toContain("维护公告");
    wrapper.unmount();
  });

  it("「发布公告」门控 ontology:task:write：无权限不渲染", async () => {
    const wrapper = await mountWithAnnouncements(["ontology:topic:read"]);
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="announce-button"]').exists()).toBe(false);
    wrapper.unmount();
  });

  it("持 task:write 渲染「发布公告」并打开弹窗", async () => {
    const wrapper = await mountWithAnnouncements(["ontology:topic:read", "ontology:task:write"]);
    await flushPromises();
    await flushPromises();
    const announceButton = wrapper.find('[data-testid="announce-button"]');
    expect(announceButton.exists()).toBe(true);
    expect(announceButton.text()).toContain("发布公告");
    await announceButton.trigger("click");
    await flushPromises();
    const dialog = wrapper.findComponent({ name: "AnnouncementFormDialog" });
    expect(dialog.exists()).toBe(true);
    expect(dialog.props("open")).toBe(true);
    expect(dialog.props("entityType")).toBe("topic");
    expect(dialog.props("entityFqn")).toBe("kafka.prod.orders");
    wrapper.unmount();
  });
});

describe("实体详情路由权限守卫", () => {
  const children = ontologyRoutes[0].children ?? [];
  const detailRoute = children.find((route) => route.name === "OntologyEntityDetail");
  const versionRoute = children.find((route) => route.name === "OntologyEntityVersionDiff");
  const guard = detailRoute?.beforeEnter as
    | ((to: { params: Record<string, string | string[]> }) => boolean | string)
    | undefined;

  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("详情与版本对比路由均挂守卫", () => {
    expect(typeof guard).toBe("function");
    expect(typeof versionRoute?.beforeEnter).toBe("function");
  });

  it("无权限访问已注册类型 → /403", () => {
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: [],
    });
    expect(guard!({ params: { entityType: "topic", fqn: "x" } })).toBe("/403");
  });

  it("持有对应权限码 → 放行", () => {
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: ["ontology:topic:read"],
    });
    expect(guard!({ params: { entityType: "topic", fqn: "x" } })).toBe(true);
  });

  it("table 进注册表后按资产权限码守卫（C2 4.1）", () => {
    const store = useUserStore();
    store.setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: [],
    });
    expect(guard!({ params: { entityType: "table", fqn: "x" } })).toBe("/403");
    store.setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: ["ontology:asset:read"],
    });
    expect(guard!({ params: { entityType: "table", fqn: "x" } })).toBe(true);
  });

  it("旧表详情路由 redirect 通用路由不 404（C2 4.2）", async () => {
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: ["ontology:asset:read"],
    });
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/", component: { template: "<div />" }, children: ontologyRoutes }],
    });
    await router.push("/ontology/tables/pg.crm.public.orders");
    expect(router.currentRoute.value.path).toBe("/ontology/entities/table/pg.crm.public.orders");
    expect(router.currentRoute.value.name).toBe("OntologyEntityDetail");
  }, 30000); // （Windows 导入链慢，见 docs/tests 本体中心应用详情布局改造冒烟测试记录） // push 会真实加载 EntityDetailPage 整条组件链，本机 vitest 冷加载实测 13s+
});

describe("协作任务入口（C10-B1 5.4）", () => {
  function mountTaskEntry(permissions: string[]) {
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions,
    });
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/ontology/entities/:entityType/:fqn", component: EntityDetailPage }],
    });
    router.push("/ontology/entities/topic/kafka.prod.orders");
    return router.isReady().then(() => mount(EntityDetailPage, { global: { plugins: [router] } }));
  }

  it("持有 ontology:task:write 渲染发起按钮，点击挂载 RequestTaskDialog", async () => {
    const wrapper = await mountTaskEntry(["ontology:topic:read", "ontology:task:write"]);
    await flushPromises();
    await flushPromises();
    const button = wrapper.find('[data-testid="request-task-button"]');
    expect(button.exists()).toBe(true);
    await button.trigger("click");
    await flushPromises();
    const dialog = wrapper.findComponent({ name: "RequestTaskDialog" });
    expect(dialog.exists()).toBe(true);
    expect(dialog.props("open")).toBe(true);
    expect(dialog.props("entityType")).toBe("topic");
    expect(dialog.props("entityFqn")).toBe("kafka.prod.orders");
    wrapper.unmount();
  });

  it("无 ontology:task:write 不渲染发起按钮", async () => {
    const wrapper = await mountTaskEntry(["ontology:topic:read"]);
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="request-task-button"]').exists()).toBe(false);
    wrapper.unmount();
  });
});
