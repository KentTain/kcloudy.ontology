/**
 * 主题详情页族批 C4 单测：
 * - ServiceTopicsTab：列表取数（topic_search_index + service 过滤）、行点击两态
 * - TopicDetailPage：四页签渲染、概览配置摘要、schema/config 空态、样本数据只读表格
 */

import type { ColumnDef } from "@tanstack/vue-table";
import { flushPromises, mount } from "@vue/test-utils";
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
    path: "/ontology/topics/kafka_prod.orders",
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
  };
});

import ServiceTopicsTab from "@/ontology/components/om/settings/services/messaging-service/ServiceTopicsTab.vue";
import TopicDetailPage from "@/ontology/components/om/settings/services/messaging-service/TopicDetailPage.vue";

const SERVICE = {
  id: "svc1",
  name: "kafka_prod",
  fullyQualifiedName: "kafka_prod",
  serviceType: "Kafka",
  deleted: false,
};

const TOPIC_ROW = {
  name: "orders",
  displayName: "订单主题",
  description: "订单事件流",
  fullyQualifiedName: "kafka_prod.orders",
};

const TOPIC_IDENTITY = {
  id: "t1",
  name: "orders",
  displayName: "订单主题",
  description: "订单事件流",
  fullyQualifiedName: "kafka_prod.orders",
  service: { name: "kafka_prod", fullyQualifiedName: "kafka_prod" },
  partitions: 3,
  retentionTime: 72,
  fields: [{ name: "order_id", dataType: "STRING", description: "订单号" }],
  config: { cleanupPolicy: "delete" },
  tags: [{ tagFQN: "Tier.Tier1", name: "Tier1" }],
};

const SAMPLE_DATA = {
  messages: [
    '{"order": "A-1", "offset": 1}',
    "plain text message",
  ],
};

function defaultRequest(rawUrl: string): unknown {
  const url = String(rawUrl).split("?")[0] ?? "";
  if (url === "/api/v1/search/query") {
    return {
      hits: { hits: [{ _source: TOPIC_ROW }], total: { value: 1 } },
    };
  }
  if (url.includes("/topics/name/")) {
    return { ...TOPIC_IDENTITY };
  }
  if (url.includes("/topics/") && url.endsWith("/sampleData")) {
    return { sampleData: SAMPLE_DATA };
  }
  return {};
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

describe("ServiceTopicsTab 主题资产页签", () => {
  it("列表取数走主题搜索索引并按 service 过滤，非交互态行名渲染整页链接", async () => {
    const wrapper = mount(ServiceTopicsTab, {
      props: {
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "topic_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();

    const searchUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("topic_search_index"));
    expect(searchUrl).toBeTruthy();
    expect(String(searchUrl)).toContain(encodeURIComponent("kafka_prod"));

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    expect(nameColumn).toBeDefined();
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: TOPIC_ROW },
          }),
      })
    );
    const link = cell.find("[data-testid='router-link']");
    expect(link.attributes("to")).toBe(`/ontology/topics/${encodeURIComponent(TOPIC_ROW.fullyQualifiedName!)}`);
    wrapper.unmount();
  });

  it("交互态行名点击发 rowActivate", async () => {
    const wrapper = mount(ServiceTopicsTab, {
      props: {
        interactive: true,
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "topic_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: TOPIC_ROW },
          }),
      })
    );
    await cell.find("button").trigger("click");
    expect(wrapper.emitted("rowActivate")?.[0]).toEqual([TOPIC_ROW.fullyQualifiedName]);
    wrapper.unmount();
  });
});

describe("TopicDetailPage 主题详情页", () => {
  function mountPage(embedded = false) {
    return mount(TopicDetailPage, {
      props: { embedded, fqn: "kafka_prod.orders" },
    });
  }

  it("四页签渲染，概览含基本信息与关键配置摘要", async () => {
    const wrapper = mountPage();
    await flushPromises();

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "字段结构", "配置", "样本数据"]);

    expect(wrapper.text()).toContain("服务归属:kafka_prod");
    expect(wrapper.text()).toContain("分区数:3");
    expect(wrapper.text()).toContain("保留期:72");
    wrapper.unmount();
  });

  it("字段结构页签渲染 schema 字段表格", async () => {
    mocks.routeQuery = { detailTab: "schema" };
    const wrapper = mountPage();
    await flushPromises();

    expect(wrapper.text()).toContain("order_id");
    expect(wrapper.text()).toContain("STRING");
    wrapper.unmount();
  });

  it("schema 缺失时字段结构页签呈 H2 空态说明", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const identity = defaultRequest(url) as Record<string, unknown>;
      if (url.includes("/topics/name/")) {
        return { ...identity, fields: undefined };
      }
      return identity;
    });
    mocks.routeQuery = { detailTab: "schema" };
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("摄取执行未写入 schema");
    wrapper.unmount();
  });

  it("配置页签渲染 config 与顶层键合并键值表", async () => {
    mocks.routeQuery = { detailTab: "config" };
    const wrapper = mountPage();
    await flushPromises();

    expect(wrapper.text()).toContain("cleanupPolicy");
    expect(wrapper.text()).toContain("delete");
    expect(wrapper.text()).toContain("partitions");
    wrapper.unmount();
  });

  it("样本数据页签只读展示消息列表与只读脚注", async () => {
    mocks.routeQuery = { detailTab: "sampleData" };
    const wrapper = mountPage();
    await flushPromises();

    expect(wrapper.text()).toContain('{"order": "A-1", "offset": 1}');
    expect(wrapper.text()).toContain("plain text message");
    expect(wrapper.text()).toContain("样本数据只读展示");
    expect(wrapper.text()).toContain("2 条样本消息");
    // 只读：无写样本/编辑动作按钮（页签触发器除外）
    const actionButtons = wrapper
      .findAll("button")
      .filter((button) => /写样本|编辑|新增/.test(button.text()));
    expect(actionButtons.length).toBe(0);
    wrapper.unmount();
  });

  it("样本数据缺失时呈空态说明", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      if (String(url).includes("/sampleData")) {
        return { sampleData: {} };
      }
      return defaultRequest(url);
    });
    mocks.routeQuery = { detailTab: "sampleData" };
    const wrapper = mountPage();
    await flushPromises();
    expect(wrapper.text()).toContain("暂无样本数据");
    wrapper.unmount();
  });

  it("嵌入态切页签不写路由", async () => {
    const wrapper = mountPage(true);
    await flushPromises();
    expect(mocks.routerReplace).not.toHaveBeenCalled();
    expect(mocks.routerPush).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});
