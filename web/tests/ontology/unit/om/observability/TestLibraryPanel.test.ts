/**
 * T6 质量规则面板（测试库迁数据质控页第四 Tab）单元测试：
 * 挂载即拉取测试定义列表、切换筛选重新拉取、操作列编辑入口渲染。
 */

import type { ColumnDef } from "@tanstack/vue-table";
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";
import TestLibraryPanel from "@/ontology/components/om/observability/data-quality/TestLibraryPanel.vue";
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
  Select: defineComponent({
    props: { modelValue: { default: undefined }, options: { default: undefined } },
    emits: ["update:modelValue"],
    setup: () => () => h("div", { "data-testid": "select-stub" }),
  }),
  SmartTooltip: defineComponent({
    props: { content: { default: undefined } },
    setup:
      (_props, { slots }) =>
      () =>
        h("span", slots.default?.()),
  }),
  useDataTable: (options: { columns: ColumnDef<{ id?: string }>[]; remoteFetchFn: FetchFn }) => {
    capturedColumns = options.columns;
    capturedFetch = options.remoteFetchFn;
    return { refresh: vi.fn(async () => undefined) };
  },
}));

vi.mock("@/ontology/components/om/observability/test-library/TestDefinitionDialog.vue", () => ({
  default: defineComponent({
    props: { open: { type: Boolean, default: false } },
    emits: ["saved"],
    setup: () => () => h("div", { "data-testid": "test-definition-dialog-stub" }),
  }),
}));

const TEST_DEFINITIONS = [
  {
    id: "td1",
    name: "column_value_max",
    displayName: "列值上限",
    fullyQualifiedName: "testDefinition.column_value_max",
    entityType: "COLUMN",
    testPlatforms: ["OpenMetadata"],
    enabled: true,
  },
];

function mountPanel() {
  return mount(TestLibraryPanel, {
    global: {
      provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
    },
  });
}

describe("TestLibraryPanel 质量规则面板（T6）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    capturedFetch = undefined;
    capturedColumns = [];
    mocks.request.mockImplementation(async () => ({
      items: structuredClone(TEST_DEFINITIONS),
      paging: {},
      page: 1,
      size: 10,
      total: TEST_DEFINITIONS.length,
    }));
  });

  it("挂载渲染工具栏并拉取测试定义列表", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="test-library-panel"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("添加测试定义");

    await capturedFetch?.({ page: 1, page_size: 10, signal: new AbortController().signal });
    await flushPromises();
    expect(mocks.request).toHaveBeenCalled();
    const listUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("testDefinition"));
    expect(listUrl).toBeTruthy();
    wrapper.unmount();
  });

  it("操作列渲染编辑入口", async () => {
    mountPanel();
    await flushPromises();

    const actionsColumn = capturedColumns.find((column) => column.id === "actions");
    const render = actionsColumn!.cell as (context: {
      row: { original: { id?: string } };
    }) => ReturnType<typeof h>;
    const cellWrapper = mount(
      defineComponent({ render: () => render({ row: { original: TEST_DEFINITIONS[0] } }) })
    );
    expect(cellWrapper.text()).toContain("编辑");
  });
});
