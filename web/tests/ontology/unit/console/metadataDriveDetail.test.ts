/**
 * 元数据与驱动器服务详情页批 B1/B2 单测（服务详情页族全量收口）：
 * - MetadataServiceDetailPage：三页签渲染、同步资产空态说明、嵌入态不写路由
 * - DriveServiceDetailPage：目录页签列表与行点击、嵌入态不写路由、整页态行点击跳文件库出口
 * - 装配钉测随 containerDetail.test.ts（11 类注册断言）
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
    path: "/ontology/connections",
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
    TabsContent: defineComponent({
      props: { value: { default: "" } },
      setup:
        (props, { slots }) =>
        () =>
          h("div", { "data-value": (props as { value?: string }).value }, slots.default?.()),
    }),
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

import MetadataServiceDetailPage from "@/ontology/components/om/settings/services/metadata-service/MetadataServiceDetailPage.vue";
import DriveServiceDetailPage from "@/ontology/components/om/settings/services/drive-service/DriveServiceDetailPage.vue";
import ServiceDirectoriesTab from "@/ontology/components/om/settings/services/drive-service/ServiceDirectoriesTab.vue";
import { CONNECTION_SELECT_NODE_KEY } from "@/ontology/components/om/connections/connection-select-node";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

const METADATA_SERVICE = {
  id: "svc-md",
  name: "atlas_prod",
  fullyQualifiedName: "atlas_prod",
  serviceType: "Atlas",
  deleted: false,
};

const DRIVE_SERVICE = {
  id: "svc-dv",
  name: "drive_prod",
  fullyQualifiedName: "drive_prod",
  serviceType: "Drive",
  deleted: false,
};

const DIRECTORY_ROW = {
  name: "team_docs",
  displayName: "团队文档目录",
  description: "团队共享文档",
  fullyQualifiedName: "drive_prod.team_docs",
};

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
  if (url.includes("/services/metadataServices/name/")) {
    return { ...METADATA_SERVICE };
  }
  if (url.includes("/services/driveServices/name/")) {
    return { ...DRIVE_SERVICE };
  }
  if (url === "/api/v1/search/query") {
    return {
      hits: { hits: [{ _source: DIRECTORY_ROW }], total: { value: 1 } },
    };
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

describe("MetadataServiceDetailPage 元数据服务详情页", () => {
  function mountPage(embedded = false) {
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
    return mount(MetadataServiceDetailPage, {
      attachTo: document.body,
      global: {
        plugins: [pinia],
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: {
          ServiceDetailShell: { template: "<div><slot name='header' /><slot /></div>" },
          ServiceDetailHeader: true,
          ServiceInsightsTab: true,
          ServiceConnectionTab: true,
          ServiceEditDialog: true,
        },
      },
      props: { embedded, fqn: "atlas_prod" },
    });
  }

  it("三页签渲染且同步资产页签呈说明文案", async () => {
    // 非嵌入态页签状态走 ?detailTab= 查询参数（路由 mock 下点击切换无效）
    mocks.routeQuery = { detailTab: "syncAssets" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "同步资产", "连接"]);
    expect(wrapper.text()).toContain("元数据服务是外部元数据平台的同步通道");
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

describe("ServiceDirectoriesTab 目录资产页签", () => {
  const mountTab = (interactive: boolean) =>
    mount(ServiceDirectoriesTab, {
      props: {
        interactive,
        permissions: PERMISSIONS,
        searchIndex: "directory_search_index",
        service: { ...DRIVE_SERVICE } as never,
      },
    });

  it("列表取数走目录索引并按 service 过滤", async () => {
    const wrapper = mountTab(false);
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();
    expect(wrapper.emitted("countChange")?.[0]).toEqual([1]);

    const searchUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("directory_search_index"));
    expect(searchUrl).toBeTruthy();
    expect(String(searchUrl)).toContain(encodeURIComponent("drive_prod"));
    wrapper.unmount();
  });

  it("行点击两态均发 rowActivate（目录详情由 document 域承接，整页态出口在服务页处理）", async () => {
    const wrapper = mountTab(true);
    await flushPromises();

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const renderCell = () =>
      mount(
        defineComponent({
          render: () =>
            (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
              row: { original: DIRECTORY_ROW },
            }),
        })
      );
    await renderCell().find("button").trigger("click");
    expect(wrapper.emitted("rowActivate")?.[0]).toEqual([DIRECTORY_ROW.fullyQualifiedName]);
    // interactive:false 也渲染 button（合并后的单分支）
    const nonInteractive = mountTab(false);
    await flushPromises();
    const nameCol2 = capturedColumns.find((column) => column.id === "name");
    const cell2 = mount(
      defineComponent({
        render: () =>
          (nameCol2!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: DIRECTORY_ROW },
          }),
      })
    );
    await cell2.find("button").trigger("click");
    expect(nonInteractive.emitted("rowActivate")?.[0]).toEqual([DIRECTORY_ROW.fullyQualifiedName]);
    nonInteractive.unmount();
    wrapper.unmount();
  });
});

describe("DriveServiceDetailPage 驱动器服务详情页", () => {
  function mountPage(embedded = false) {
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
    return mount(DriveServiceDetailPage, {
      global: {
        plugins: [pinia],
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: {
          ServiceDetailShell: { template: "<div><slot name='header' /><slot /></div>" },
          ServiceDetailHeader: true,
          ServiceInsightsTab: true,
          ServiceConnectionTab: true,
          ServiceEditDialog: true,
        },
      },
      props: { embedded, fqn: "drive_prod" },
    });
  }

  it("三页签渲染且目录页签内容挂载", async () => {
    mocks.routeQuery = { detailTab: "directories" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "目录", "连接"]);
    expect(wrapper.find("[data-testid='data-table-stub']").exists()).toBe(true);
    wrapper.unmount();
  });

  it("嵌入态不写路由且 selectNode 已注入", async () => {
    mocks.routeQuery = { detailTab: "directories" };
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
    const wrapper = mount(DriveServiceDetailPage, {
      global: {
        plugins: [pinia],
        provide: {
          [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }),
          [CONNECTION_SELECT_NODE_KEY]: mocks.selectNode,
        },
        stubs: {
          ServiceDetailShell: { template: "<div><slot name='header' /><slot /></div>" },
          ServiceDetailHeader: true,
          ServiceInsightsTab: true,
          ServiceConnectionTab: true,
          ServiceEditDialog: true,
        },
      },
      props: { embedded: true, fqn: "drive_prod" },
    });
    await flushPromises();
    expect(mocks.routerReplace).not.toHaveBeenCalled();
    expect(mocks.routerPush).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("整页态目录行点击跳文件库出口（H1：目录详情由 document 域承接）", async () => {
    // 非嵌入态未 provide selectNode → handleDirectoryActivate 走 router.push 分支
    mocks.routeQuery = { detailTab: "directories" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    // DataTable 桩下行 cell 不执行：经 findComponent 直发 rowActivate 验证整页态出口
    const tabChild = wrapper.findComponent(ServiceDirectoriesTab);
    tabChild.vm.$emit("rowActivate", DIRECTORY_ROW.fullyQualifiedName);
    await flushPromises();
    expect(mocks.routerPush).toHaveBeenCalledWith("/document/libraries");
    wrapper.unmount();
  });
});
