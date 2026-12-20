/**
 * 仪表板详情页族批 A3 单测：
 * - ServiceDashboardsTab：列表取数（dashboard_search_index + service 过滤）、行点击两态
 * - DashboardDetailPage：两页签渲染、图表空态与表格、嵌入态不写路由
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
    path: "/ontology/dashboards/superset_prod.sales",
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
    SmartTooltip: defineComponent({
      props: { content: { default: "" } },
      setup:
        (_props, { slots }) =>
        () =>
          h("span", slots.default?.()),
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
    ScrollArea: defineComponent({
      setup:
        (_props, { slots }) =>
        () =>
          h("div", slots.default?.()),
    }),
  };
});

import ServiceDashboardsTab from "@/ontology/components/om/settings/services/dashboard-service/ServiceDashboardsTab.vue";
import DashboardDetailPage from "@/ontology/components/om/settings/services/dashboard-service/DashboardDetailPage.vue";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";

const SERVICE = {
  id: "svc1",
  name: "superset_prod",
  fullyQualifiedName: "superset_prod",
  serviceType: "Superset",
  deleted: false,
};

const DASHBOARD_ROW = {
  name: "sales",
  displayName: "销售看板",
  description: "销售域日报看板",
  fullyQualifiedName: "superset_prod.sales",
};

const DASHBOARD_DETAIL = {
  name: "sales",
  displayName: "销售看板",
  description: "销售域日报看板",
  fullyQualifiedName: "superset_prod.sales",
  service: { name: "superset_prod", fullyQualifiedName: "superset_prod" },
  charts: [
    { name: "成交趋势", chartType: "line", sourceUrl: "https://superset/explore/1" },
    { name: "区域分布", chartType: "pie" },
  ],
};

function defaultRequest(rawUrl: string): unknown {
  const url = String(rawUrl).split("?")[0] ?? "";
  if (url === "/api/v1/search/query") {
    return {
      hits: { hits: [{ _source: DASHBOARD_ROW }], total: { value: 1 } },
    };
  }
  if (url.includes("/dashboards/name/")) {
    return { ...DASHBOARD_DETAIL };
  }
  return {};
}

beforeEach(() => {
  vi.clearAllMocks();
  document.body.innerHTML = "";
  mocks.routeQuery = {};
  capturedFetches.length = 0;
  capturedColumns = [];
  mocks.request.mockImplementation(async (url: string) => defaultRequest(String(url)));
});

afterEach(() => {
  document.body.innerHTML = "";
});

describe("ServiceDashboardsTab 仪表板资产页签", () => {
  it("列表取数走仪表板索引并按 service 过滤，非交互态行名渲染整页链接", async () => {
    const wrapper = mount(ServiceDashboardsTab, {
      props: {
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "dashboard_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();

    const searchUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("dashboard_search_index"));
    expect(searchUrl).toBeTruthy();
    expect(String(searchUrl)).toContain(encodeURIComponent("superset_prod"));

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    expect(nameColumn).toBeDefined();
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: DASHBOARD_ROW },
          }),
      })
    );
    const link = cell.find("[data-testid='router-link']");
    expect(link.attributes("to")).toBe(
      `/ontology/dashboards/${encodeURIComponent(DASHBOARD_ROW.fullyQualifiedName!)}`
    );
    wrapper.unmount();
  });

  it("交互态行名点击发 rowActivate", async () => {
    const wrapper = mount(ServiceDashboardsTab, {
      props: {
        interactive: true,
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "dashboard_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: DASHBOARD_ROW },
          }),
      })
    );
    await cell.find("button").trigger("click");
    expect(wrapper.emitted("rowActivate")?.[0]).toEqual([DASHBOARD_ROW.fullyQualifiedName]);
    wrapper.unmount();
  });
});

describe("DashboardDetailPage 仪表板详情页", () => {
  function mountPage(embedded = false) {
    const pinia = createPinia();
    setActivePinia(pinia);
    return mount(DashboardDetailPage, {
      global: { plugins: [pinia] },
      props: { embedded, fqn: "superset_prod.sales" },
    });
  }

  it("两页签渲染，概览基本信息齐备", async () => {
    const wrapper = mountPage();
    await flushPromises();

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "图表"]);

    expect(wrapper.text()).toContain("销售看板");
    expect(wrapper.text()).toContain("服务归属:superset_prod");
    wrapper.unmount();
  });

  it("图表页签渲染载荷 charts 表格", async () => {
    // 非嵌入态页签状态走 ?detailTab= 查询参数（路由 mock 静态读取）
    mocks.routeQuery = { detailTab: "charts" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(wrapper.find("[data-testid='dashboard-chart-table']").exists()).toBe(true);
    expect(wrapper.text()).toContain("成交趋势");
    expect(wrapper.text()).toContain("line");
    expect(wrapper.text()).toContain("区域分布");
    wrapper.unmount();
  });

  it("无图表呈 H1 空态说明", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/dashboards/name/")) {
        return { ...detail, charts: [] };
      }
      return detail;
    });
    mocks.routeQuery = { detailTab: "charts" };
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("仪表板载荷未内嵌图表");
    wrapper.unmount();
  });

  it("嵌入态不写路由", async () => {
    const wrapper = mountPage(true);
    await flushPromises();
    expect(mocks.routerReplace).not.toHaveBeenCalled();
    expect(mocks.routerPush).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});
