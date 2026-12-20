/**
 * 工作流详情页族批 B7 单测：
 * - ServicePipelinesTab：列表取数（service+pipelineService 过滤）、行点击
 *   交互态发 rowActivate / 非交互态渲染整页链接、徽标回退 payload.pipelineStatuses
 * - PipelineDetailPage：四页签渲染、嵌入态不写路由且查看服务走 selectNode
 * - PipelineExecutionsTab：批次列表、行展开任务明细 H1 空态
 * - PipelineTasksDag：无依赖退化任务表格、有依赖树形展开、无任务空态
 */

import type { ColumnDef } from "@tanstack/vue-table";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
  routeQuery: {} as Record<string, unknown>,
  routerReplace: vi.fn(),
  routerPush: vi.fn(),
  selectNode: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

vi.mock("vue-router", () => ({
  RouterLink: defineComponent({
    props: { to: { default: undefined } },
    setup:
      (props, { slots }) =>
      () =>
        h("a", { "data-testid": "router-link", to: (props as { to?: string }).to }, slots.default?.()),
  }),
  useRoute: () => ({
    path: "/ontology/pipelines/hr_pg_metadata",
    params: {},
    query: mocks.routeQuery,
  }),
  useRouter: () => ({ replace: mocks.routerReplace, push: mocks.routerPush }),
}));

type FetchFn = (params: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}) => Promise<unknown>;

const capturedFetches: FetchFn[] = [];
let capturedColumns: ColumnDef<Record<string, unknown>>[] = [];

vi.mock("@/components", async () => {
  const { Badge } = await import("@/components/ui/badge");
  const { Button } = await import("@/components/ui/button");
  const { Tabs, TabsContent, TabsList, TabsTrigger } = await import("@/components/ui/tabs");
  return {
    Badge,
    Button,
    Tabs,
    TabsContent,
    TabsList,
    TabsTrigger,
    DataTable: defineComponent({
      props: { dataTable: { default: undefined }, fixedLayout: { default: false } },
      setup: () => () => h("div", { "data-testid": "data-table-stub" }),
    }),
    useDataTable: (options: {
      columns: ColumnDef<Record<string, unknown>>[];
      remoteFetchFn?: FetchFn;
    }) => {
      capturedColumns = options.columns;
      if (options.remoteFetchFn) {
        capturedFetches.push(options.remoteFetchFn);
      }
      return { refresh: vi.fn(async () => undefined) };
    },
    DescriptionList: defineComponent({
      props: { items: { default: () => [] } },
      setup:
        (props) =>
        () =>
          h(
            "div",
            { "data-testid": "description-list-stub" },
            (props.items as Array<{ label: string; value?: unknown }>)
              .map((item) => `${item.label}:${item.value ?? ""}`)
              .join("|")
          ),
    }),
    StatCard: defineComponent({
      props: { label: { default: "" }, value: { default: "" } },
      setup:
        (props) =>
        () =>
          h("div", { "data-testid": "stat-card-stub" }, `${props.label}:${props.value}`),
    }),
  };
});

import ServicePipelinesTab from "@/ontology/components/om/settings/services/pipeline-service/ServicePipelinesTab.vue";
import PipelineDetailPage from "@/ontology/components/om/settings/services/pipeline-service/PipelineDetailPage.vue";
import PipelineExecutionsTab from "@/ontology/components/om/settings/services/pipeline-service/PipelineExecutionsTab.vue";
import PipelineTasksDag from "@/ontology/components/om/settings/services/pipeline-service/PipelineTasksDag.vue";
import { CONNECTION_SELECT_NODE_KEY } from "@/ontology/components/om/connections/connection-select-node";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

const SERVICE = {
  id: "svc1",
  name: "airflow_svc",
  fullyQualifiedName: "airflow_svc",
  serviceType: "Airflow",
  deleted: false,
};

const INGESTION_ROW = {
  id: "p1",
  name: "airflow_svc.metadata",
  displayName: "Airflow 元数据采集",
  fullyQualifiedName: "airflow_svc.metadata",
  service: { id: "svc1", name: "airflow_svc", fullyQualifiedName: "airflow_svc" },
  pipelineStatuses: {
    runId: "r0",
    timestamp: 1737000000000,
    pipelineState: "success",
  },
};

const RUN_ROWS = [
  { runId: "r1", executionStatus: "success", timestamp: 1737000100000, endedAt: "2026-01-16T02:00:00Z" },
  { runId: "r2", executionStatus: "failed", timestamp: 1737000200000, endedAt: null },
];

const PERMISSIONS = {
  create: true,
  delete: true,
  deletePipelines: true,
  edit: true,
  editPipelines: true,
  view: true,
  viewDeleted: false,
  viewPipelines: true,
};

function defaultRequest(rawUrl: string): unknown {
  const url = String(rawUrl).split("?")[0] ?? "";
  if (url === "/api/v1/services/ingestionPipelines") {
    return { data: [INGESTION_ROW], paging: { total: 1 } };
  }
  if (url.includes("/services/ingestionPipelines/") && url.includes("/pipelineStatus")) {
    return {
      data: [
        {
          runId: "r0",
          timestamp: 1737000000000,
          executionStatus: [{ executionStatus: "success", startDate: 1737000000000 }],
        },
      ],
    };
  }
  if (url.includes("/services/pipelineServices/name/")) {
    return { ...SERVICE };
  }
  if (url.includes("/pipelines/name/") && url.endsWith("/tasks")) {
    return { data: [] };
  }
  if (url.includes("/pipelines/name/") && url.endsWith("/observability")) {
    return { data: [], dataAvailable: false };
  }
  if (url === "/api/v1/pipelines/metrics") {
    return { totalRuns: 8, successful: 6, failed: 2, pending: 0, skipped: 0 };
  }
  if (url === "/api/v1/pipelines/executionTrend") {
    return { data: [{ date: "2026-01-16", successful: 6, failed: 2, pending: 0, skipped: 0, totalRuns: 8 }], dataAvailable: true };
  }
  if (url === "/api/v1/pipelines/runtimeTrend") {
    return { data: [{ date: "2026-01-16", minRuntime: 10, maxRuntime: 90, avgRuntime: 40 }], dataAvailable: true };
  }
  if (url.startsWith("/api/v1/pipelines/") && url.endsWith("/status")) {
    return { data: RUN_ROWS, paging: { total: 2 } };
  }
  if (url.includes("/services/ingestionPipelines/name/")) {
    return { ...INGESTION_ROW, description: "元数据采集工作流" };
  }
  return {};
}

function mountPage() {
  const pinia = createPinia();
  setActivePinia(pinia);
  useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
  return mount(PipelineDetailPage, {
    global: {
      plugins: [pinia],
      provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
      stubs: { InsightLineChart: true },
    },
    props: { fqn: "hr_pg_metadata" },
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  mocks.routeQuery = {};
  capturedFetches.length = 0;
  capturedColumns = [];
  mocks.request.mockImplementation(async (url: string) => defaultRequest(String(url)));
});

afterEach(() => {
  document.body.innerHTML = "";
});

describe("ServicePipelinesTab 工作流资产页签", () => {
  it("列表取数按 service+pipelineService 过滤，非交互态行名渲染整页链接", async () => {
    const wrapper = mount(ServicePipelinesTab, {
      props: {
        permissions: PERMISSIONS,
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();

    const listUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.startsWith("/api/v1/services/ingestionPipelines?"));
    expect(listUrl).toContain("serviceType=pipelineService");
    expect(listUrl).toContain("service=airflow_svc");

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    expect(nameColumn).toBeDefined();
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: INGESTION_ROW },
          }),
      })
    );
    const link = cell.find("[data-testid='router-link']");
    expect(link.exists()).toBe(true);
    expect(link.attributes("to")).toBe(`/ontology/pipelines/${encodeURIComponent(INGESTION_ROW.fullyQualifiedName)}`);
    wrapper.unmount();
  });

  it("交互态行名点击发 rowActivate；运行记录缺失回退 payload.pipelineStatuses", async () => {
    const wrapper = mount(ServicePipelinesTab, {
      props: {
        interactive: true,
        permissions: PERMISSIONS,
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: INGESTION_ROW },
          }),
      })
    );
    await cell.find("button").trigger("click");
    expect(wrapper.emitted("rowActivate")?.[0]).toEqual([INGESTION_ROW.fullyQualifiedName]);

    // 徽标列回退 payload.pipelineStatuses（pipelineState=success）
    const statusColumn = capturedColumns.find((column) => column.id === "latestStatus");
    const statusCell = mount(
      defineComponent({
        render: () =>
          (statusColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: { ...INGESTION_ROW } },
          }),
      })
    );
    await flushPromises();
    expect(statusCell.text()).toContain("Success");
    wrapper.unmount();
  });
});

describe("PipelineDetailPage 工作流详情页", () => {
  it("四页签渲染，概览执行统计与基本信息取数", async () => {
    const wrapper = mountPage();
    await flushPromises();

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "执行记录", "任务编排", "可观测"]);

    expect(wrapper.text()).toContain("执行总数:8");
    expect(wrapper.text()).toContain("成功:6");
    expect(wrapper.text()).toContain("失败:2");
    expect(wrapper.text()).toContain("元数据采集工作流");
    wrapper.unmount();
  });

  it("嵌入态切页签不写路由，查看服务经 selectNode 回服务", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
    const wrapper = mount(PipelineDetailPage, {
      global: {
        plugins: [pinia],
        provide: {
          [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }),
          [CONNECTION_SELECT_NODE_KEY]: mocks.selectNode,
        },
        stubs: { InsightLineChart: true },
      },
      props: { embedded: true, fqn: "hr_pg_metadata" },
    });
    await flushPromises();

    await wrapper.find("button[type='button']").trigger("click");
    expect(mocks.selectNode).toHaveBeenCalledWith("service", SERVICE.fullyQualifiedName, "pipelines");
    expect(mocks.routerReplace).not.toHaveBeenCalled();
    expect(mocks.routerPush).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("整页态查看服务跳服务详情路由", async () => {
    const wrapper = mountPage();
    await flushPromises();

    const buttons = wrapper.findAll("button");
    const viewService = buttons.find((button) => button.text().includes("查看服务"));
    await viewService!.trigger("click");
    expect(mocks.routerPush).toHaveBeenCalledWith(
      `/ontology/settings/service/pipelines/${encodeURIComponent(SERVICE.fullyQualifiedName)}`
    );
    wrapper.unmount();
  });

  it("整页态 detailTab=executions 直达执行记录页签", async () => {
    mocks.routeQuery = { detailTab: "executions" };
    const wrapper = mountPage();
    await flushPromises();

    expect(wrapper.text()).toContain("Success");
    expect(wrapper.text()).toContain("Failed");
    expect(wrapper.text()).not.toContain("执行总数");
    wrapper.unmount();
  });
});

describe("PipelineExecutionsTab 执行记录页签", () => {
  function mountExecutions() {
    return mount(PipelineExecutionsTab, { props: { fqn: "hr_pg_metadata" } });
  }

  it("批次列表渲染状态与时间，无记录时空态", async () => {
    const wrapper = mountExecutions();
    await flushPromises();
    expect(wrapper.text()).toContain("Success");
    expect(wrapper.text()).toContain("Failed");

    mocks.request.mockImplementation(async () => ({ data: [], paging: { total: 0 } }));
    const empty = mountExecutions();
    await flushPromises();
    expect(empty.text()).toContain("暂无执行记录");
    empty.unmount();
    wrapper.unmount();
  });

  it("行展开任务明细，payload 无任务呈 H1 空态说明", async () => {
    const wrapper = mountExecutions();
    await flushPromises();

    await wrapper.findAll("button").find((button) => button.text().includes("Success"))!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("摄取执行未写入任务清单");
    wrapper.unmount();
  });

  it("任务清单有数据时展开区渲染任务行", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      if (String(url).includes("/tasks")) {
        return {
          data: [{ name: "extract", displayName: "抽取", description: "源端抽取" }],
        };
      }
      return defaultRequest(String(url));
    });
    const wrapper = mountExecutions();
    await flushPromises();
    await wrapper.findAll("button").find((button) => button.text().includes("Success"))!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("extract");
    expect(wrapper.text()).toContain("抽取");
    wrapper.unmount();
  });
});

describe("PipelineTasksDag 任务编排页签", () => {
  function mountDag(tasks: unknown[]) {
    mocks.request.mockImplementation(async (url: string) => {
      if (String(url).includes("/tasks")) {
        return { data: tasks };
      }
      return defaultRequest(String(url));
    });
    return mount(PipelineTasksDag, { props: { fqn: "hr_pg_metadata" } });
  }

  it("无任务呈 H1 空态说明", async () => {
    const wrapper = mountDag([]);
    await flushPromises();
    expect(wrapper.text()).toContain("摄取执行未写入任务清单");
    wrapper.unmount();
  });

  it("无依赖字段退化为任务表格", async () => {
    const wrapper = mountDag([{ name: "a" }, { name: "b", displayName: "B" }]);
    await flushPromises();
    expect(wrapper.text()).toContain("任务名");
    expect(wrapper.text()).toContain("显示名");
    expect(wrapper.text()).toContain("B");
    wrapper.unmount();
  });

  it("有依赖时树形展开节点卡而非表格", async () => {
    const wrapper = mountDag([{ name: "a", onSuccess: ["b"] }, { name: "b" }]);
    await flushPromises();
    expect(wrapper.text()).not.toContain("任务名");
    expect(wrapper.text()).toContain("a");
    expect(wrapper.text()).toContain("b");
    wrapper.unmount();
  });

  it("多父下游仅被首个父节点认领，不重复渲染", async () => {
    // 徽标显示 displayName：计数=1 证明 shared 节点只渲染一次（name 会在描述回退行再现）
    const wrapper = mountDag([
      { name: "root1", onSuccess: ["shared"] },
      { name: "root2", onSuccess: ["shared"] },
      { name: "shared", displayName: "共享任务" },
    ]);
    await flushPromises();
    expect(wrapper.text()).toContain("共享任务");
    expect((wrapper.text().match(/共享任务/g) ?? []).length).toBe(1);
    wrapper.unmount();
  });

  it("纯环任务图无自然根时取首个任务兜底展开且不死循环", async () => {
    const wrapper = mountDag([{ name: "loop_a", onSuccess: ["loop_b"] }, { name: "loop_b", onSuccess: ["loop_a"] }]);
    await flushPromises();
    expect(wrapper.text()).toContain("loop_a");
    expect(wrapper.text()).toContain("loop_b");
    wrapper.unmount();
  });

  it("根下游环链按生成树展开，环边被 visited 阻断", async () => {
    const wrapper = mountDag([
      { name: "entry", onSuccess: ["c1"] },
      { name: "c1", onSuccess: ["c2"], displayName: "环一" },
      { name: "c2", onSuccess: ["c1"], displayName: "环二" },
    ]);
    await flushPromises();
    expect(wrapper.text()).toContain("entry");
    expect(wrapper.text()).toContain("环一");
    expect(wrapper.text()).toContain("环二");
    expect((wrapper.text().match(/环一/g) ?? []).length).toBe(1);
    wrapper.unmount();
  });
});
