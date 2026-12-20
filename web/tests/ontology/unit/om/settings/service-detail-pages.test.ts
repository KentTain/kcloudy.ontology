/**
 * 服务设置页连接器徽章/门禁/八类详情页冒烟：
 * - AddServiceDialog step1：白名单类型卡片带徽章可选，台账 missing 可选并标「暂不可用」排后就绪类型，Custom 恒可选且无徽章
 * - ServicesTable 类型列：连接器徽章与类型并列渲染（ready/missing 两态）
 * - GenericServiceDetailPage：八类配置驱动的详情壳，资产 tab 按类别索引取数，空索引呈空态
 */

import type { ColumnDef } from "@tanstack/vue-table";
import { DOMWrapper, flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
  get: vi.fn(),
  routeQuery: {} as Record<string, unknown>,
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

vi.mock("@/framework/api/client", () => ({
  apiClient: { get: mocks.get },
}));

vi.mock("vue-router", () => ({
  RouterLink: defineComponent({
    props: { to: { default: undefined } },
    setup:
      (_props, { slots }) =>
      () =>
        h("a", slots.default?.()),
  }),
  useRoute: () => ({
    path: "/ontology/settings/service/messaging/x",
    params: {},
    query: mocks.routeQuery,
  }),
  useRouter: () => ({ replace: vi.fn() }),
}));

type FetchFn = (params: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}) => Promise<unknown>;

const capturedFetches: FetchFn[] = [];
let capturedColumns: ColumnDef<{ serviceType?: string }>[] = [];

vi.mock("@/components", async () => {
  const { Badge } = await import("@/components/ui/badge");
  const { Steps } = await import("@/components/common/navigation");
  return {
    Badge,
    Steps,
    Select: defineComponent({
      props: { modelValue: { default: undefined }, options: { default: undefined } },
      emits: ["update:modelValue"],
      setup: () => () => h("div", { "data-testid": "select-stub" }),
    }),
    UniversalSelect: defineComponent({
      props: { modelValue: { default: undefined }, options: { default: undefined } },
      emits: ["update:modelValue"],
      setup: () => () => h("div", { "data-testid": "universal-select-stub" }),
    }),
    SmartTooltip: defineComponent({
      props: { content: { default: "" } },
      setup:
        (_props, { slots }) =>
        () =>
          h("span", slots.default?.()),
    }),
    DataTable: defineComponent({
      props: { dataTable: { default: undefined }, fixedLayout: { default: false } },
      setup: () => () => h("div", { "data-testid": "data-table-stub" }),
    }),
    useDataTable: (options: {
      columns: ColumnDef<{ serviceType?: string }>[];
      remoteFetchFn?: FetchFn;
    }) => {
      capturedColumns = options.columns;
      if (options.remoteFetchFn) {
        capturedFetches.push(options.remoteFetchFn);
      }
      return { refresh: vi.fn(async () => undefined) };
    },
  };
});

import AddServiceDialog from "@/ontology/components/om/settings/services/AddServiceDialog.vue";
import GenericServiceDetailPage from "@/ontology/components/om/settings/services/common/service-detail/GenericServiceDetailPage.vue";
import ServicesTable from "@/ontology/components/om/settings/services/ServicesTable.vue";
import { serviceDetailCategoryConfigs } from "@/ontology/components/om/settings/services/service-detail-category-configs";
import { getServiceCategoryOption } from "@/ontology/components/om/settings/services/services-options";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

const LEDGER = [
  {
    name: "kafka",
    category: "messaging",
    extras: "kafka",
    status: "ready",
    missingDeps: [],
    installHint: "",
  },
  {
    name: "superset",
    category: "dashboard",
    extras: "superset",
    status: "ready",
    missingDeps: [],
    installHint: "",
  },
  {
    name: "redpanda",
    category: "messaging",
    extras: "redpanda",
    status: "missing",
    missingDeps: ["redpanda"],
    installHint: "uv pip install redpanda",
  },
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

const SERVICE = {
  id: "svc1",
  name: "kafka_prod",
  fullyQualifiedName: "kafka_prod",
  serviceType: "Kafka",
  deleted: false,
};

function mountDialog(category = "messagingServices") {
  // reka-ui Dialog 经 Portal 传送到 body：attachTo 后从 document.body 查询
  return mount(AddServiceDialog, {
    attachTo: document.body,
    global: {
      provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
    },
    props: { currentServiceCategory: category as never, open: true },
  });
}

function cardByLabel(_wrapper: ReturnType<typeof mount>, label: string) {
  const buttons = Array.from(document.body.querySelectorAll("button"));
  const found = buttons.find((button) => button.textContent?.includes(label));
  return found ? new DOMWrapper(found) : undefined;
}

beforeEach(() => {
  vi.clearAllMocks();
  mocks.routeQuery = {};
  capturedFetches.length = 0;
  capturedColumns = [];
  mocks.get.mockResolvedValue({ data: LEDGER });
  mocks.request.mockImplementation(async (url: string) => {
    if (url.startsWith("/api/v1/search/query")) {
      return {
        hits: {
          hits: [
            { _source: { name: "orders_topic", fullyQualifiedName: "kafka_prod.orders_topic" } },
          ],
          total: { value: 1 },
        },
      };
    }
    if (
      url.includes("/services/messagingServices/name/") ||
      url.includes("/services/metadataServices/name/")
    ) {
      return { ...SERVICE };
    }
    if (url.startsWith("/api/v1/services/ingestionPipelines")) {
      return { data: [], paging: { total: 0 } };
    }
    return {};
  });
});

describe("AddServiceDialog 连接器门禁（配置前可见依赖状态）", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("白名单内类型可选且带连接器徽章", async () => {
    const wrapper = mountDialog();
    await flushPromises();

    const kafkaCard = cardByLabel(wrapper, "Kafka");
    expect(kafkaCard).toBeDefined();
    expect(kafkaCard!.attributes("disabled")).toBeUndefined();

    const badge = kafkaCard!.find("[data-testid='connector-badge-kafka']");
    expect(badge.exists()).toBe(true);
    expect(badge.text()).toBe("就绪");
  });

  it("台账 missing 类型可选并标注暂不可用排后就绪类型，未覆盖类型放行", async () => {
    const wrapper = mountDialog();
    await flushPromises();

    const redpandaCard = cardByLabel(wrapper, "Redpanda");
    expect(redpandaCard).toBeDefined();
    expect(redpandaCard!.attributes("disabled")).toBeUndefined();
    expect(redpandaCard!.text()).toContain("暂不可用");
    expect(redpandaCard!.find("[data-testid='connector-badge-redpanda']").exists()).toBe(false);

    // 台账未覆盖视同就绪（与后端 require_connector 放行语义一致）
    const kinesisCard = cardByLabel(wrapper, "Kinesis");
    expect(kinesisCard!.attributes("disabled")).toBeUndefined();

    // 就绪/未覆盖连接器置顶，台账 missing 排后（暂不可用仍可选）
    const cardTexts = Array.from(document.body.querySelectorAll("button")).map(
      (button) => button.textContent ?? ""
    );
    const kafkaIndex = cardTexts.findIndex((text) => text.includes("Kafka"));
    const kinesisIndex = cardTexts.findIndex((text) => text.includes("Kinesis"));
    const redpandaIndex = cardTexts.findIndex((text) => text.includes("Redpanda"));
    expect(kafkaIndex).toBeLessThan(redpandaIndex);
    expect(kinesisIndex).toBeLessThan(redpandaIndex);
  });

  it("Custom 通用类型恒可选且不渲染台账徽章", async () => {
    const wrapper = mountDialog();
    await flushPromises();

    const customCard = cardByLabel(wrapper, "Custom Messaging");
    expect(customCard).toBeDefined();
    expect(customCard!.attributes("disabled")).toBeUndefined();
    expect(customCard!.text()).not.toContain("暂不可用");
    expect(customCard!.find("[data-testid^='connector-badge-']").exists()).toBe(false);
  });
});

describe("ServicesTable 类型列连接器徽章", () => {
  function renderTypeCell(serviceType?: string) {
    const typeColumn = capturedColumns.find((column) => column.id === "serviceType");
    expect(typeColumn).toBeDefined();
    const cellFn = typeColumn!.cell! as (context: {
      row: { original: { serviceType?: string } };
    }) => ReturnType<typeof h>;
    return mount(
      defineComponent({
        render: () => cellFn({ row: { original: { serviceType } } }),
      })
    );
  }

  it("类型徽章并列渲染 ready/missing 状态", async () => {
    const option = getServiceCategoryOption("dashboards");
    mount(ServicesTable, {
      global: {
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { AddServiceDialog: true },
      },
      props: {
        category: { ...option!, serviceCategory: "dashboardServices" },
        permissions: PERMISSIONS,
      },
    });
    await flushPromises();

    const readyCell = renderTypeCell("Superset");
    expect(readyCell.text()).toContain("Superset");
    expect(readyCell.find("[data-testid='connector-badge-superset']").text()).toBe("就绪");

    const missingCell = renderTypeCell("Redpanda");
    expect(missingCell.find("[data-testid='connector-badge-redpanda']").text()).toBe("缺依赖");
  });

  it("Custom 类型与空类型不渲染台账徽章", async () => {
    const option = getServiceCategoryOption("dashboards");
    mount(ServicesTable, {
      global: {
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { AddServiceDialog: true },
      },
      props: {
        category: { ...option!, serviceCategory: "dashboardServices" },
        permissions: PERMISSIONS,
      },
    });
    await flushPromises();

    expect(
      renderTypeCell("CustomDatabase").find("[data-testid^='connector-badge-']").exists()
    ).toBe(false);
    expect(renderTypeCell(undefined).text()).toBe("-");
  });
});

describe("GenericServiceDetailPage 详情冒烟", () => {
  const DETAIL_STUBS = {
    ServiceDetailHeader: true,
    ServiceInsightsTab: true,
    ServiceAgentsTab: true,
    ServiceConnectionTab: true,
    ServiceEditDialog: true,
  };

  function mountDetail(
    config: (typeof serviceDetailCategoryConfigs)[keyof typeof serviceDetailCategoryConfigs],
    fqn: string
  ) {
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
    return mount(GenericServiceDetailPage, {
      global: {
        plugins: [pinia],
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: DETAIL_STUBS,
      },
      props: { config: config!, fqn },
    });
  }

  it("消息服务：四个 tab 渲染且资产查询命中 topic 索引", async () => {
    // Radix Tabs 仅挂载激活 tab，经路由 query 直达资产 tab
    mocks.routeQuery = { detailTab: "topics" };
    const wrapper = mountDetail(serviceDetailCategoryConfigs.messaging, "kafka_prod");
    await flushPromises();

    expect(wrapper.text()).toContain("概览");
    expect(wrapper.text()).toContain("主题");
    expect(wrapper.text()).toContain("代理");
    expect(wrapper.text()).toContain("连接");

    expect(capturedFetches.length).toBeGreaterThan(0);
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();

    const searchUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("topic_search_index"));
    expect(searchUrl).toBeTruthy();
  });

  it("元数据服务：搜索索引为空时资产 tab 呈空态说明", async () => {
    mocks.routeQuery = { detailTab: "syncAssets" };
    const wrapper = mountDetail(serviceDetailCategoryConfigs.metadata, "atlas_prod");
    await flushPromises();

    expect(wrapper.text()).toContain("同步资产");
    expect(wrapper.text()).toContain("元数据服务是外部元数据平台的同步通道");
  });
});
