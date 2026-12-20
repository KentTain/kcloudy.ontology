/**
 * 采集任务列表 PipelinesTable 单元测试：
 * 恒全量（跨服务直 list，默认不传 serviceType）、附所属数据源服务列与
 * 失败重试操作列（failed 最近运行出重试按钮，点击重新部署）；
 * 数据源类型筛选（defaultServiceType 预置 / 顶部选择器收窄）。
 */

import type { ColumnDef } from "@tanstack/vue-table";
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";
import PipelinesTable from "@/ontology/components/om/settings/services/PipelinesTable.vue";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

type FetchFn = (params: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}) => Promise<unknown>;

let capturedFetch: FetchFn | undefined;
let capturedColumns: ColumnDef<{ id?: string }>[] = [];

vi.mock("@/components", () => ({
  DataTable: defineComponent({
    props: { dataTable: { default: undefined } },
    setup: () => () => h("div", { "data-testid": "data-table-stub" }),
  }),
  UniversalSelect: defineComponent({
    name: "UniversalSelect",
    props: { modelValue: { default: undefined }, options: { default: undefined } },
    emits: ["update:modelValue"],
    setup: () => () => h("div", { "data-testid": "universal-select-stub" }),
  }),
  useDataTable: (options: { columns: ColumnDef<{ id?: string }>[]; remoteFetchFn: FetchFn }) => {
    capturedColumns = options.columns;
    capturedFetch = options.remoteFetchFn;
    return { refresh: vi.fn(async () => undefined) };
  },
}));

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

const PIPELINES = [
  {
    id: "p1",
    name: "snowflake_metadata",
    displayName: "Snowflake 元数据采集",
    fullyQualifiedName: "snowflake_prod.snowflake_metadata",
    deployed: true,
    enabled: true,
    pipelineType: "metadata",
    service: {
      id: "s1",
      name: "snowflake_prod",
      displayName: "Snowflake 生产库",
      type: "databaseServices",
    },
    pipelineStatuses: { pipelineState: "failed", timestamp: 1760000000000 },
  },
  {
    id: "p2",
    name: "mysql_metadata",
    fullyQualifiedName: "mysql_prod.mysql_metadata",
    deployed: true,
    enabled: true,
    pipelineType: "metadata",
    service: { id: "s2", name: "mysql_prod", type: "databaseServices" },
    pipelineStatuses: { pipelineState: "success", timestamp: 1760000000000 },
  },
];

function mountTable(props: Record<string, unknown>) {
  return mount(PipelinesTable, {
    props: props as never,
    global: {
      provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
    },
  });
}

async function triggerFetch() {
  await capturedFetch?.({ page: 1, page_size: 20, signal: new AbortController().signal });
  await flushPromises();
}

function listUrl() {
  const urls = mocks.request.mock.calls
    .map(([url]) => String(url))
    .filter((url) => url.startsWith("/api/v1/services/ingestionPipelines?"));
  return urls.at(-1);
}

function renderCell(
  cell: NonNullable<ColumnDef<{ id?: string }>["cell"]>,
  original: { id?: string }
) {
  const render = cell as (context: { row: { original: { id?: string } } }) => ReturnType<typeof h>;
  return mount(
    defineComponent({
      render: () => render({ row: { original } }),
    })
  );
}

describe("PipelinesTable 全量列表（连接库工作流 Tab）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    capturedFetch = undefined;
    capturedColumns = [];
    mocks.request.mockImplementation(async (url: string) => {
      if (url === "/api/v1/services/ingestionPipelines/status") {
        return {};
      }
      if (url.includes("/pipelineStatus")) {
        return { data: [] };
      }
      if (url.startsWith("/api/v1/services/ingestionPipelines?")) {
        return { data: structuredClone(PIPELINES), paging: { total: PIPELINES.length } };
      }
      return { data: [] };
    });
  });

  it("默认全量：请求不携带 serviceType", async () => {
    mountTable({ permissions: PERMISSIONS });
    await flushPromises();
    await triggerFetch();

    expect(listUrl()).toBeTruthy();
    expect(listUrl()).not.toContain("serviceType");
  });

  it("defaultServiceType 预置数据源类型筛选", async () => {
    mountTable({ defaultServiceType: "testSuite", permissions: PERMISSIONS });
    await flushPromises();
    await triggerFetch();

    expect(listUrl()).toContain("serviceType=testSuite");
  });

  it("类目切换联动：defaultServiceType 变化时重置筛选", async () => {
    const wrapper = mountTable({ defaultServiceType: "databaseService", permissions: PERMISSIONS });
    await flushPromises();
    await triggerFetch();
    expect(listUrl()).toContain("serviceType=databaseService");

    await wrapper.setProps({ defaultServiceType: "testSuite" });
    await flushPromises();
    await triggerFetch();
    expect(listUrl()).toContain("serviceType=testSuite");
  });

  it("顶部数据源类型选择器收窄后按 serviceType 请求", async () => {
    const wrapper = mountTable({ permissions: PERMISSIONS });
    await flushPromises();

    const selects = wrapper.findAllComponents({ name: "UniversalSelect" });
    selects[0]!.vm.$emit("update:modelValue", { label: "数据库", value: "databaseService" });
    await flushPromises();

    await triggerFetch();
    expect(listUrl()).toContain("serviceType=databaseService");
  });

  it("数据源类型选择器清空后回到全量", async () => {
    const wrapper = mountTable({ permissions: PERMISSIONS });
    await flushPromises();

    const selects = wrapper.findAllComponents({ name: "UniversalSelect" });
    selects[0]!.vm.$emit("update:modelValue", { label: "数据库", value: "databaseService" });
    await flushPromises();
    selects[0]!.vm.$emit("update:modelValue", null);
    await flushPromises();

    await triggerFetch();
    expect(listUrl()).not.toContain("serviceType");
  });

  it("列含所属数据源服务与失败重试列", async () => {
    mountTable({ permissions: PERMISSIONS });
    await flushPromises();

    const columnIds = capturedColumns.map((column) => column.id);
    expect(columnIds).toContain("service");
    expect(columnIds).toContain("retry");

    const serviceColumn = capturedColumns.find((column) => column.id === "service");
    const serviceCell = renderCell(serviceColumn!.cell!, PIPELINES[0]);
    expect(serviceCell.text()).toContain("Snowflake 生产库");
  });

  it("failed 最近运行渲染重试按钮，点击触发重新部署", async () => {
    mountTable({ permissions: PERMISSIONS });
    await flushPromises();

    const retryColumn = capturedColumns.find((column) => column.id === "retry");
    const failedCell = renderCell(retryColumn!.cell!, PIPELINES[0]);
    const button = failedCell.find("button");
    expect(button.text()).toBe("重试");

    await button.trigger("click");
    await flushPromises();

    const deployUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url === "/api/v1/services/ingestionPipelines/deploy/p1");
    expect(deployUrl).toBeTruthy();

    const successCell = renderCell(retryColumn!.cell!, PIPELINES[1]);
    expect(successCell.text()).toBe("-");
  });
});
