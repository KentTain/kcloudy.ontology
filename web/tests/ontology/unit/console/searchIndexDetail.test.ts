/**
 * 搜索服务详情页族批 B3 单测：
 * - ServiceSearchIndexesTab：列表取数（search_entity_search_index + service 过滤）、行点击两态、countChange
 * - SearchIndexDetailPage：两页签渲染、检索调优、字段表格与空态、嵌入态不写路由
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
    path: "/ontology/search-indexes/es_prod.products_index",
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

import ServiceSearchIndexesTab from "@/ontology/components/om/settings/services/search-service/ServiceSearchIndexesTab.vue";
import SearchIndexDetailPage from "@/ontology/components/om/settings/services/search-service/SearchIndexDetailPage.vue";

const SERVICE = {
  id: "svc1",
  name: "es_prod",
  fullyQualifiedName: "es_prod",
  serviceType: "Elasticsearch",
  deleted: false,
};

const INDEX_ROW = {
  name: "products_index",
  displayName: "商品检索索引",
  description: "商品全文检索",
  fullyQualifiedName: "es_prod.products_index",
};

const INDEX_DETAIL = {
  name: "products_index",
  displayName: "商品检索索引",
  description: "商品全文检索",
  fullyQualifiedName: "es_prod.products_index",
  service: { name: "es_prod", fullyQualifiedName: "es_prod" },
  searchTerm: "product_name",
  boost: 2.5,
  fields: [
    { name: "product_name", dataType: "STRING", description: "商品名" },
    { name: "price", dataType: "DOUBLE" },
  ],
};

function defaultRequest(rawUrl: string): unknown {
  const url = String(rawUrl).split("?")[0] ?? "";
  if (url === "/api/v1/search/query") {
    return {
      hits: { hits: [{ _source: INDEX_ROW }], total: { value: 1 } },
    };
  }
  if (url.includes("/searchIndexes/name/")) {
    return { ...INDEX_DETAIL };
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

describe("ServiceSearchIndexesTab 索引资产页签", () => {
  it("列表取数走搜索实体索引并按 service 过滤，非交互态行名渲染整页链接", async () => {
    const wrapper = mount(ServiceSearchIndexesTab, {
      props: {
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "search_entity_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();
    expect(wrapper.emitted("countChange")?.[0]).toEqual([1]);

    const searchUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("search_entity_search_index"));
    expect(searchUrl).toBeTruthy();
    expect(String(searchUrl)).toContain(encodeURIComponent("es_prod"));

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: INDEX_ROW },
          }),
      })
    );
    const link = cell.find("[data-testid='router-link']");
    expect(link.attributes("to")).toBe(
      `/ontology/search-indexes/${encodeURIComponent(INDEX_ROW.fullyQualifiedName!)}`
    );
    wrapper.unmount();
  });

  it("交互态行名点击发 rowActivate", async () => {
    const wrapper = mount(ServiceSearchIndexesTab, {
      props: {
        interactive: true,
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "search_entity_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: INDEX_ROW },
          }),
      })
    );
    await cell.find("button").trigger("click");
    expect(wrapper.emitted("rowActivate")?.[0]).toEqual([INDEX_ROW.fullyQualifiedName]);
    wrapper.unmount();
  });
});

describe("SearchIndexDetailPage 搜索索引详情页", () => {
  function mountPage(embedded = false) {
    const pinia = createPinia();
    setActivePinia(pinia);
    return mount(SearchIndexDetailPage, {
      global: { plugins: [pinia] },
      props: { embedded, fqn: "es_prod.products_index" },
    });
  }

  it("两页签渲染，概览含检索调优参数", async () => {
    const wrapper = mountPage();
    await flushPromises();

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "字段"]);
    expect(wrapper.text()).toContain("检索字段:product_name");
    expect(wrapper.text()).toContain("权重:2.5");
    wrapper.unmount();
  });

  it("字段页签渲染载荷字段表格", async () => {
    mocks.routeQuery = { detailTab: "fields" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));

    expect(wrapper.find("[data-testid='search-index-field-table']").exists()).toBe(true);
    expect(wrapper.text()).toContain("product_name");
    expect(wrapper.text()).toContain("商品名");
    wrapper.unmount();
  });

  it("无字段呈空态说明", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/searchIndexes/name/")) {
        return { ...detail, fields: [] };
      }
      return detail;
    });
    mocks.routeQuery = { detailTab: "fields" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(wrapper.text()).toContain("载荷未携带字段结构");
    wrapper.unmount();
  });

  it("检索调优缺失时呈提示", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/searchIndexes/name/")) {
        const { searchTerm, boost, ...rest } = detail;
        void searchTerm;
        void boost;
        return rest;
      }
      return detail;
    });
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("载荷未携带检索调优参数");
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
