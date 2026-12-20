/**
 * 模型详情页族批 B4 单测：
 * - ServiceMlModelsTab：列表取数（mlmodel_search_index + service 过滤）、行点击两态
 * - MlModelDetailPage：四页签渲染、特征/超参空态、活动流列表与失败重试、嵌入态不写路由
 * - MLModelEditDialog：超参 JSON 校验、json-patch add/replace 提交契约、无变化不提交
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
  userHasPermission: vi.fn(() => true),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

vi.mock("@/framework/stores", () => ({
  useUserStore: () => ({
    hasPermission: (code: string) => mocks.userHasPermission(code),
  }),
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
    path: "/ontology/mlmodels/sklearn_prod.churn_model",
    params: {},
    query: mocks.routeQuery,
  }),
  useRouter: () => ({ replace: mocks.routerReplace, push: mocks.routerPush }),
}));

vi.mock("vue-sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
    warning: vi.fn(),
  },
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
  const {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
  } = await import("@/components/ui/dialog");
  const {
    FormControl,
    FormField,
    FormItem,
    FormLabel,
    FormMessage,
  } = await import("@/components/ui/form");
  const { Input } = await import("@/components/ui/input");
  const { Textarea } = await import("@/components/ui/textarea");
  return {
    Badge,
    Button,
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    FormControl,
    FormField,
    FormItem,
    FormLabel,
    FormMessage,
    Input,
    Textarea,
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

import ServiceMlModelsTab from "@/ontology/components/om/settings/services/ml-model-service/ServiceMlModelsTab.vue";
import MlModelServiceDetailPage from "@/ontology/components/om/settings/services/ml-model-service/MlModelServiceDetailPage.vue";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";
import MlModelDetailPage from "@/ontology/components/om/settings/services/ml-model-service/MlModelDetailPage.vue";
import MLModelEditDialog from "@/ontology/components/om/settings/services/ml-model-service/MLModelEditDialog.vue";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

const SERVICE = {
  id: "svc1",
  name: "sklearn_prod",
  fullyQualifiedName: "sklearn_prod",
  serviceType: "Sklearn",
  deleted: false,
};

const MODEL_ROW = {
  name: "churn_model",
  displayName: "流失预测模型",
  algorithm: "RandomForestClassifier",
  fullyQualifiedName: "sklearn_prod.churn_model",
};

const MODEL_DETAIL = {
  id: "ml-1",
  name: "churn_model",
  displayName: "流失预测模型",
  description: "客户流失预测",
  fullyQualifiedName: "sklearn_prod.churn_model",
  service: { name: "sklearn_prod", fullyQualifiedName: "sklearn_prod" },
  algorithm: "RandomForestClassifier",
  target: "churn",
  mlFeatures: [
    { name: "tenure_months", dataType: "INTEGER", description: "在网月数" },
    { name: "monthly_charge", dataType: "DOUBLE" },
  ],
  mlHyperParameters: { n_estimators: 200, max_depth: 8 },
};

function defaultRequest(rawUrl: string): unknown {
  const url = String(rawUrl).split("?")[0] ?? "";
  if (url === "/api/v1/search/query") {
    return {
      hits: { hits: [{ _source: MODEL_ROW }], total: { value: 1 } },
    };
  }
  if (url.includes("/mlmodels/name/")) {
    return { ...MODEL_DETAIL };
  }
  if (url.includes("/services/mlmodelServices/name/")) {
    return { ...SERVICE };
  }
  if (url === "/api/v1/feed") {
    return {
      data: [
        {
          id: "t1",
          message: "更新了基础信息",
          createdBy: "u1",
          createdByName: "测试用户",
          threadTs: 1737000000000,
        },
      ],
      paging: { total: 1 },
    };
  }
  return {};
}

function bodyText(): string {
  return document.body.textContent ?? "";
}

beforeEach(() => {
  vi.clearAllMocks();
  document.body.innerHTML = "";
  mocks.routeQuery = {};
  capturedFetches.length = 0;
  capturedColumns = [];
  mocks.userHasPermission.mockReturnValue(true);
  mocks.request.mockImplementation(async (url: string) => defaultRequest(String(url)));
});

afterEach(() => {
  document.body.innerHTML = "";
});

describe("ServiceMlModelsTab 模型资产页签", () => {
  it("列表取数走模型索引并按 service 过滤，非交互态行名渲染整页链接", async () => {
    const wrapper = mount(ServiceMlModelsTab, {
      props: {
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "mlmodel_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();
    await capturedFetches[0]!({ page: 1, page_size: 20, signal: new AbortController().signal });
    await flushPromises();
    expect(wrapper.emitted("countChange")?.[0]).toEqual([1]);

    const searchUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("mlmodel_search_index"));
    expect(searchUrl).toBeTruthy();
    expect(String(searchUrl)).toContain(encodeURIComponent("sklearn_prod"));

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    expect(nameColumn).toBeDefined();
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: MODEL_ROW },
          }),
      })
    );
    const link = cell.find("[data-testid='router-link']");
    expect(link.attributes("to")).toBe(
      `/ontology/mlmodels/${encodeURIComponent(MODEL_ROW.fullyQualifiedName!)}`
    );
    wrapper.unmount();
  });

  it("交互态行名点击发 rowActivate", async () => {
    const wrapper = mount(ServiceMlModelsTab, {
      props: {
        interactive: true,
        permissions: { create: true, delete: true, deletePipelines: true, edit: true, editPipelines: true, view: true, viewDeleted: false, viewPipelines: true },
        searchIndex: "mlmodel_search_index",
        service: { ...SERVICE } as never,
      },
    });
    await flushPromises();

    const nameColumn = capturedColumns.find((column) => column.id === "name");
    const cell = mount(
      defineComponent({
        render: () =>
          (nameColumn!.cell! as (context: { row: { original: unknown } }) => ReturnType<typeof h>)({
            row: { original: MODEL_ROW },
          }),
      })
    );
    await cell.find("button").trigger("click");
    expect(wrapper.emitted("rowActivate")?.[0]).toEqual([MODEL_ROW.fullyQualifiedName]);
    wrapper.unmount();
  });
});

describe("MlModelDetailPage 模型详情页", () => {
  function mountPage(embedded = false) {
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
    return mount(MlModelDetailPage, {
      global: { plugins: [pinia] },
      props: { embedded, fqn: "sklearn_prod.churn_model" },
    });
  }

  it("四页签渲染，概览含算法与预测目标", async () => {
    const wrapper = mountPage();
    await flushPromises();

    const triggers = wrapper.findAll("[role='tab']").map((tab) => tab.text());
    expect(triggers).toEqual(["概览", "特征", "详情", "活动流"]);
    expect(wrapper.text()).toContain("算法:RandomForestClassifier");
    expect(wrapper.text()).toContain("预测目标:churn");
    wrapper.unmount();
  });

  it("特征页签渲染载荷特征表格", async () => {
    // 非嵌入态页签状态走 ?detailTab= 查询参数（路由 mock 下点击切换无效）
    mocks.routeQuery = { detailTab: "features" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(wrapper.text()).toContain("tenure_months");
    expect(wrapper.text()).toContain("在网月数");
    expect(wrapper.text()).toContain("monthly_charge");
    wrapper.unmount();
  });

  it("详情页签渲染超参键值与完整载荷折叠", async () => {
    mocks.routeQuery = { detailTab: "detail" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(wrapper.text()).toContain("n_estimators");
    expect(wrapper.text()).toContain("200");
    const trigger = wrapper.findAll("button").find((button) => button.text().includes("完整载荷"))!;
    await trigger.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain('"max_depth": 8');
    wrapper.unmount();
  });

  it("特征缺失呈空态说明", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const detail = defaultRequest(url) as Record<string, unknown>;
      if (String(url).includes("/mlmodels/name/")) {
        return { ...detail, mlFeatures: [] };
      }
      return detail;
    });
    mocks.routeQuery = { detailTab: "features" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(wrapper.text()).toContain("模型载荷未携带特征列表");
    wrapper.unmount();
  });

  it("活动流页签列表渲染署名与时间", async () => {
    mocks.routeQuery = { detailTab: "activity" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(wrapper.find("[data-testid='mlmodel-activity-list']").exists()).toBe(true);
    expect(wrapper.text()).toContain("更新了基础信息");
    expect(wrapper.text()).toContain("测试用户");
    wrapper.unmount();
  });

  it("活动流失败呈错误与重试", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      if (String(url).split("?")[0] === "/api/v1/feed") {
        throw new Error("活动流服务不可用");
      }
      return defaultRequest(url);
    });
    mocks.routeQuery = { detailTab: "activity" };
    const wrapper = mountPage();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(wrapper.text()).toContain("活动流服务不可用");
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

describe("MLModelEditDialog 编辑弹窗", () => {
  const IDENTITY = {
    id: "ml-1",
    displayName: "流失预测模型",
    description: "",
    algorithm: "RandomForestClassifier",
    target: "",
    mlHyperParameters: { n_estimators: 100 },
  };

  function mountDialog(identity: unknown = IDENTITY) {
    const pinia = createPinia();
    setActivePinia(pinia);
    // 契约测试以 stub 内联 Dialog 壳（绕 reka Portal），断言聚焦提交契约
    return mount(
      MLModelEditDialog,
      {
        attachTo: document.body,
        global: {
          plugins: [pinia],
          stubs: {
            Dialog: defineComponent({
              props: { open: { default: false } },
              template: "<div v-if=\"open\"><slot /></div>",
            }),
            DialogContent: { template: "<div><slot /></div>" },
            DialogHeader: { template: "<div><slot /></div>" },
            DialogTitle: { template: "<div><slot /></div>" },
            DialogDescription: { template: "<div><slot /></div>" },
            DialogFooter: { template: "<div><slot /></div>" },
          },
        },
        props: { identity: identity as never, open: true },
      }
    );
  }

  async function save(wrapper: ReturnType<typeof mountDialog>) {
    const save = wrapper.findAll("button").find((button) => button.text().includes("保存"))!;
    await save.trigger("click");
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
  }

  it("已存在键 replace、新增键 add 提交 json-patch", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    const textarea = wrapper.find("[data-testid='mlmodel-hyper-params'] textarea, [data-testid='mlmodel-hyper-params']");
    await textarea.setValue('{"n_estimators": 200}');
    const target = wrapper.findAll("input").find((input) => input.attributes("placeholder") === "例如 churn")!;
    await target.setValue("churn");
    await save(wrapper);

    const patchCall = mocks.request.mock.calls.find(
      ([url, init]) => String(url).includes("/mlmodels/ml-1") && (init as RequestInit)?.method === "PATCH"
    );
    expect(patchCall).toBeTruthy();
    const patch = JSON.parse((patchCall![1] as RequestInit).body as string) as Array<{
      op: string;
      path: string;
      value?: unknown;
    }>;
    // mlHyperParameters 已存在 → replace；target 原空串→新值 → add
    const hyper = patch.find((op) => op.path === "/mlHyperParameters");
    const targetOp = patch.find((op) => op.path === "/target");
    expect(hyper?.op).toBe("replace");
    expect(targetOp?.op).toBe("add");
    wrapper.unmount();
  });

  it("超参 JSON 非法时校验拦截不提交", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    const textarea = wrapper.find("[data-testid='mlmodel-hyper-params']");
    await textarea.setValue("{not json");
    await save(wrapper);
    expect(
      mocks.request.mock.calls.filter(([url, init]) => (init as RequestInit)?.method === "PATCH").length
    ).toBe(0);
    expect(wrapper.text()).toContain("超参数须为 JSON 对象");
    wrapper.unmount();
  });

  it("超参清空发 remove 且不误 replace", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    const textarea = wrapper.find("[data-testid='mlmodel-hyper-params']");
    await textarea.setValue("");
    await save(wrapper);
    const patchCall = mocks.request.mock.calls.find(
      ([url, init]) => String(url).includes("/mlmodels/ml-1") && (init as RequestInit)?.method === "PATCH"
    );
    expect(patchCall).toBeTruthy();
    const patch = JSON.parse((patchCall![1] as RequestInit).body as string) as Array<{
      op: string;
      path: string;
    }>;
    expect(patch.find((op) => op.path === "/mlHyperParameters")?.op).toBe("remove");
    wrapper.unmount();
  });

  it("内容未变化不提交", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    await save(wrapper);
    expect(
      mocks.request.mock.calls.filter(([url, init]) => (init as RequestInit)?.method === "PATCH").length
    ).toBe(0);
    wrapper.unmount();
  });

  it("装配：服务详情页模型页签内容渲染（插槽名大小写钉测）", async () => {
    // 回归钉测：F1 动态插槽 #mlmodels 小写错配致「模型」页签空白
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: true, roles: [], teams: [] };
    mocks.routeQuery = { detailTab: "mlModels" };
    const wrapper = mount(MlModelServiceDetailPage, {
      attachTo: document.body,
      global: {
        plugins: [pinia],
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: {
          // Shell 带插槽须透传内容（default stub 会吞掉整树）
          ServiceDetailShell: { template: "<div><slot name='header' /><slot /></div>" },
          ServiceDetailHeader: true,
          ServiceInsightsTab: true,
          ServiceConnectionTab: true,
          ServiceEditDialog: true,
        },
      },
      props: { fqn: "sklearn_prod" },
    });
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 30));
    // 非嵌入态页签状态走 ?detailTab= 查询参数（路由 mock 下点击切换无效）
    expect(
      wrapper.find("[data-testid='data-table-stub']").exists() ||
        document.body.querySelector("[data-testid='data-table-stub']")
    ).toBeTruthy();
    wrapper.unmount();
  });

  it("无写权限不显示编辑入口", async () => {
    mocks.userHasPermission.mockReturnValue(false);
    const pinia = createPinia();
    setActivePinia(pinia);
    useMetadataUserStore().user = { id: "u1", name: "tester", isAdmin: false, roles: [], teams: [] };
    const wrapper = mount(MlModelDetailPage, {
      global: { plugins: [pinia] },
      props: { embedded: true, fqn: "sklearn_prod.churn_model" },
    });
    await flushPromises();
    expect(wrapper.find("[data-testid='mlmodel-edit']").exists()).toBe(false);
    wrapper.unmount();
  });
});
