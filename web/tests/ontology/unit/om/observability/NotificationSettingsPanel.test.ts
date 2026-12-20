/**
 * T7 通知设置面板（原设置组通知提醒页迁订阅通知页内 Tab）单元测试：
 * 挂载即按 Notification 类型拉取订阅列表、操作列编辑入口渲染。
 */

import type { ColumnDef } from "@tanstack/vue-table";
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";
import NotificationSettingsPanel from "@/ontology/components/om/observability/alerts/NotificationSettingsPanel.vue";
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

vi.mock("@/ontology/components/om/observability/alerts/AlertFormDialog.vue", () => ({
  default: defineComponent({
    props: {
      alertType: { type: String, default: undefined },
      mode: { type: String, default: undefined },
    },
    emits: ["saved"],
    setup: () => () => h("div", { "data-testid": "alert-form-dialog-stub" }),
  }),
}));

const SUBSCRIPTIONS = [
  {
    id: "sub1",
    name: "nightly_notify",
    displayName: "夜间通知",
    fullyQualifiedName: "nightly_notify",
    provider: "user",
    filteringRules: { resources: ["table"] },
    destinations: [{ category: "Webhook", type: "webhook" }],
  },
];

function mountPanel() {
  return mount(NotificationSettingsPanel, {
    global: {
      provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
    },
  });
}

describe("NotificationSettingsPanel 通知设置面板（T7）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    capturedFetch = undefined;
    capturedColumns = [];
    mocks.request.mockImplementation(async () => ({
      data: structuredClone(SUBSCRIPTIONS),
      paging: { total: SUBSCRIPTIONS.length },
    }));
  });

  it("挂载渲染工具栏并按 Notification 类型拉取订阅列表", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="notification-settings-panel"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("添加通知");

    await capturedFetch?.({ page: 1, page_size: 10, signal: new AbortController().signal });
    await flushPromises();
    const listUrl = mocks.request.mock.calls
      .map(([url]) => String(url))
      .find((url) => url.includes("eventSubscriptions") && url.includes("alertType=Notification"));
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
      defineComponent({ render: () => render({ row: { original: SUBSCRIPTIONS[0] } }) })
    );
    expect(cellWrapper.text()).toContain("编辑");
  });
});
