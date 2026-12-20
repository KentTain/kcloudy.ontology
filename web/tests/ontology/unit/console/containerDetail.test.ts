/**
 * 存储服务详情页族批 A3 单测：
 * - ServiceContainersTab：列表取数（storage_search_index + service 过滤）、行点击两态、countChange
 * - ContainerDetailPage：两页签渲染、存储画像统计卡、数据模型空态与 JSON 折叠、嵌入态不写路由
 */

import type { ColumnDef } from "@tanstack/vue-table";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
  routeQuery: {} as Record<string, unknown>,
  routerReplace: vi.fn(),
  routerPush: vi.fn(),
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
    path: "/ontology/containers/s3_prod.raw_zone",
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

import ServiceContainersTab from "@/ontology/components/om/settings/services/storage-service/ServiceContainersTab.vue";
import ContainerDetailPage from "@/ontology/components/om/settings/services/storage-service/ContainerDetailPage.vue";
import { serviceDetailCategoryConfigs } from "@/ontology/components/om/settings/services/service-detail-category-configs";
import StorageServiceDetailPage from "@/ontology/components/om/settings/services/storage-service/StorageServiceDetailPage.vue";
import SearchServiceDetailPage from "@/ontology/components/om/settings/services/search-service/SearchServiceDetailPage.vue";

const SERVICE = {
  id: "svc1",
  name: "s3_prod",
  fullyQualifiedName: "s3_prod",
  serviceType: "S3",
  deleted: false,
};

const CONTAINER_ROW = {
  name: "raw_zone",
  displayName: "数据湖原始区",
  description: "原始数据落地区",
  fullyQualifiedName: "s3_prod.raw_zone",
};

const CONTAINER_DETAIL = {
  name: "raw_zone",
  displayName: "数据湖原始区",
  description: "原始数据落地区",
  fullyQualifiedName: "s3_prod.raw_zone",
  service: { name: "s3_prod", fullyQualifiedName: "s3_prod" },
  numberOfObjects: 1234,
  size: 5 * 1024 * 1024 * 1024,
  fileFormats: ["parquet", "csv"],
  partitioned: true,
  dataModel: { fields: [{ name: "id" }] },
};

function defaultRequest(rawUrl: string): unknown {
  const url = String(rawUrl).split("?")[0] ?? "";
  if (url === "/api/v1/search/query") {
    return {
      hits: { hits: [{ _source: CONTAINER_ROW }], total: { value: 1 } },
    };
  }
  if (url.includes("/containers/name/")) {
    return { ...CONTAINER_DETAIL };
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

describe("ServiceContainersTab 容器资产页签", () => {
  it("列表取数走存储索引并按 service 过滤，非交互态行名渲染整页链接", async () => {
    const wrapper = mount(ServiceContainersTab, {
      props: {
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "container_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();
    expect(wrapper.emitted("countChange")?.[0]).toEqual([1]);

    const searchUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("container_search_index"));
    expect(searchUrl).toBeTruthy();
    expect(String(searchUrl)).toContain(encodeURIComponent("s3_prod"));

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: CONTAINER_ROW },
          }),
      })
    );
    const link = cell.find("[data-testid='router-link']");
    expect(link.attributes("to")).toBe(
      `/ontology/containers/${encodeURIComponent(CONTAINER_ROW.fullyQualifiedName!)}`
    );
    wrapper.unmount();
  });

  it("交互态行名点击发 rowActivate", async () => {
    const wrapper = mount(ServiceContainersTab, {
      props: {
        interactive: true,
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "container_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: CONTAINER_ROW },
          }),
      })
    );
    await cell.find("button").trigger("click");
    expect(wrapper.emitted("rowActivate")?.[0]).toEqual([CONTAINER_ROW.fullyQualifiedName]);
    wrapper.unmount();
  });
});

describe("ContainerDetailPage 容器详情页", () => {
  function mountPage(embedded = false) {
    const pinia = createPinia();
    setActivePinia(pinia);
    return mount(ContainerDetailPage, {
      global: { plugins: [pinia] },
      props: { embedded, fqn: "s3_prod.raw_zone" },
    });
  }

  it("两页签渲染，概览含存储画像统计卡", async () => {
    const wrapper = mountPage();
    await flushPromises();

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "数据模型"]);
    expect(wrapper.text()).toContain("对象数量:1234");
    expect(wrapper.text()).toContain("存储大小:5 GB");
    expect(wrapper.text()).toContain("分区:是");
    wrapper.unmount();
  });

  it("数据模型页签折叠展开渲染 JSON", async () => {
    mocks.routeQuery = { detailTab: "dataModel" };
    const wrapper = mountPage();
    await flushPromises();
    const trigger = wrapper.findAll("button").find((button) => button.text().includes("数据模型 JSON"))!;
    await trigger.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain('"fields"');
    wrapper.unmount();
  });

  it("无数据模型呈空态说明", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/containers/name/")) {
        return { ...detail, dataModel: undefined };
      }
      return detail;
    });
    mocks.routeQuery = { detailTab: "dataModel" };
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("载荷未携带数据模型");
    wrapper.unmount();
  });

  it("存储画像缺失时呈提示不渲染统计卡", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/containers/name/")) {
        const { numberOfObjects, size, fileFormats, partitioned, ...rest } = detail;
        void numberOfObjects;
        void size;
        void fileFormats;
        void partitioned;
        return rest;
      }
      return detail;
    });
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("载荷未携带存储画像");
    expect(wrapper.find("[data-testid='stat-card-stub']").exists()).toBe(false);
    wrapper.unmount();
  });

  it("嵌入态不写路由", async () => {
    const wrapper = mountPage(true);
    await flushPromises();
    expect(mocks.routerReplace).not.toHaveBeenCalled();
    expect(mocks.routerPush).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("存储画像 0 值正常渲染（不为缺失）", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/containers/name/")) {
        return { ...detail, numberOfObjects: 0, size: 0 };
      }
      return detail;
    });
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("对象数量:0");
    expect(wrapper.text()).toContain("存储大小:0 B");
    wrapper.unmount();
  });

  it("dataModel 非对象形态（字符串/数组）呈空态", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/containers/name/")) {
        return { ...detail, dataModel: "bad" };
      }
      return detail;
    });
    mocks.routeQuery = { detailTab: "dataModel" };
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("载荷未携带数据模型");
    wrapper.unmount();
  });

  it("configs 装配钉测：全部类目 detailComponent 注册指向对应组件（11 类全量收口）", () => {
    // 回归钉测：F1 storages 漏注册 detailComponent 致专属页不可达（沉默替换未命中教训）；
    // databases/api 为 ConnectionContentSwitch 硬编码分支不在 configs；数据观测仅工作流视图无服务详情
    expect(serviceDetailCategoryConfigs.storages?.detailComponent).toBe(StorageServiceDetailPage);
    expect(serviceDetailCategoryConfigs.search?.detailComponent).toBe(SearchServiceDetailPage);
    expect(serviceDetailCategoryConfigs.dashboards?.detailComponent).toBeDefined();
    expect(serviceDetailCategoryConfigs["ml-models"]?.detailComponent).toBeDefined();
    expect(serviceDetailCategoryConfigs.messaging?.detailComponent).toBeDefined();
    expect(serviceDetailCategoryConfigs.pipelines?.detailComponent).toBeDefined();
    expect(serviceDetailCategoryConfigs.metadata?.detailComponent).toBeDefined();
    expect(serviceDetailCategoryConfigs.drives?.detailComponent).toBeDefined();
  });
});
