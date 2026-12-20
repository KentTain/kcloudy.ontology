/**
 * columns tab 配套操作测试（C8 任务 6.1-6.4）
 * A: EntityColumnBulkEditDialog——replace/add ops 组装、未选中禁用、失败呈现
 * B: EntityCustomMetricTab 列绑定下拉——选列/清空=表级/空 columns 兜底
 */

import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  patchEntityById: vi.fn(async () => ({ id: "t1" })),
}));
vi.mock("@/ontology/api/shared/entityDataPlane", () => ({
  putTableCustomMetric: vi.fn(async () => ({})),
  deleteTableCustomMetric: vi.fn(async () => ({})),
}));
vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn(
    (error: { response?: { data?: { detail?: string } } }, fallback: string) =>
      error?.response?.data?.detail ?? fallback
  ),
}));

import { putTableCustomMetric } from "@/ontology/api/shared/entityDataPlane";
import { patchEntityById } from "@/ontology/api/shared/entityEngine";
import EntityColumnBulkEditDialog from "@/ontology/components/detail/EntityColumnBulkEditDialog.vue";
import EntityColumnsTab from "@/ontology/components/detail/EntityColumnsTab.vue";
import EntityCustomMetricTab from "@/ontology/components/detail/EntityCustomMetricTab.vue";

const COLUMNS = [
  { name: "id", dataType: "BIGINT", description: "主键" },
  { name: "user_id", dataType: "VARCHAR" },
];

function setInput(testId: string, value: string) {
  const input = document.body.querySelector(`[data-testid="${testId}"] input`) as HTMLInputElement;
  input.value = value;
  input.dispatchEvent(new Event("input"));
}

function clickAt(testId: string) {
  (document.body.querySelector(`[data-testid="${testId}"] input`) as HTMLInputElement)?.click();
}

function clickButton(testId: string) {
  (document.body.querySelector(`[data-testid="${testId}"]`) as HTMLButtonElement)?.click();
}

/** Modal 内容 teleport 到 body，跨用例清场防止上一个弹窗残留干扰 querySelector */
afterEach(() => {
  document.body.innerHTML = "";
});

beforeEach(() => {
  vi.clearAllMocks();
});

function mountDialog(props?: Record<string, unknown>) {
  return mount(EntityColumnBulkEditDialog, {
    props: {
      open: true,
      collection: "tables",
      tableId: "t1",
      columns: COLUMNS,
      ...props,
    },
  });
}

describe("EntityColumnBulkEditDialog 批量编辑", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  it("提交组 replace/add ops 单次 PATCH /tables/{id}（原值缺失用 add）", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    expect(document.body.querySelector('[data-testid="column-bulk-dialog"]')).toBeTruthy();

    clickAt("bulk-column-id");
    // v-model checkbox 读 el._modelValue（beforeUpdate 才刷新），两次点击间不 flush 会丢第一次选择
    await flushPromises();
    clickAt("bulk-column-user_id");
    setInput("bulk-description-input", "统一描述");
    setInput("bulk-tags-input", "PII, Sensitive");
    await flushPromises();
    clickButton("submit-bulk-edit");
    await flushPromises();

    expect(patchEntityById).toHaveBeenCalledTimes(1);
    const [collection, tableId, ops] = vi.mocked(patchEntityById).mock.calls[0];
    expect(collection).toBe("tables");
    expect(tableId).toBe("t1");
    expect(ops).toEqual([
      { op: "replace", path: "/columns/0/description", value: "统一描述" },
      { op: "add", path: "/columns/0/tags", value: ["PII", "Sensitive"] },
      { op: "add", path: "/columns/1/description", value: "统一描述" },
      { op: "add", path: "/columns/1/tags", value: ["PII", "Sensitive"] },
    ]);
    expect(wrapper.emitted("refreshed")).toBeTruthy();
    expect(wrapper.emitted("update:open")?.[0]).toEqual([false]);
  });

  it("未选中列时提交禁用", async () => {
    mountDialog();
    await flushPromises();
    const submit = document.body.querySelector(
      '[data-testid="submit-bulk-edit"]'
    ) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
  });

  it("失败展示后端错误且弹窗不关", async () => {
    vi.mocked(patchEntityById).mockRejectedValueOnce({
      response: { data: { detail: "PATCH 结果未通过载荷校验" } },
    });
    const wrapper = mountDialog();
    await flushPromises();

    clickAt("bulk-column-id");
    setInput("bulk-description-input", "新描述");
    await flushPromises();
    clickButton("submit-bulk-edit");
    await flushPromises();

    const error = document.body.querySelector('[data-testid="bulk-edit-error"]');
    expect(error?.textContent).toContain("PATCH 结果未通过载荷校验");
    expect(wrapper.emitted("update:open")).toBeUndefined();
  });
});

describe("EntityColumnsTab 批量编辑入口", () => {
  it("入口按钮打开弹窗，成功后向上 emit refreshed", async () => {
    const wrapper = mount(EntityColumnsTab, {
      props: { columns: COLUMNS, collection: "tables", tableId: "t1" },
    });
    await flushPromises();

    expect(wrapper.find('[data-testid="columns-bulk-edit"]').exists()).toBe(true);
    await wrapper.find('[data-testid="columns-bulk-edit"]').trigger("click");
    await flushPromises();
    expect(document.body.querySelector('[data-testid="column-bulk-dialog"]')).toBeTruthy();

    clickAt("bulk-column-id");
    setInput("bulk-description-input", "统一描述");
    await flushPromises();
    clickButton("submit-bulk-edit");
    await flushPromises();

    expect(patchEntityById).toHaveBeenCalledTimes(1);
    expect(wrapper.emitted("refreshed")).toBeTruthy();
  });

  it("无 tableId 时入口隐藏", () => {
    const wrapper = mount(EntityColumnsTab, { props: { columns: COLUMNS } });
    expect(wrapper.find('[data-testid="columns-bulk-edit"]').exists()).toBe(false);
  });
});

const METRIC_ENTITY = {
  id: "t1",
  name: "orders",
  fullyQualifiedName: "pg.crm.public.orders",
  customMetrics: [{ name: "avg_amount", columnName: null, metricType: "AVERAGE" }],
  columns: [{ name: "order_amount" }, { name: "order_id" }],
};

function mountMetricTab(columns?: unknown[] | null) {
  return mount(EntityCustomMetricTab, {
    props: {
      collection: "tables",
      entityType: "table",
      entity: (columns === null
        ? { ...METRIC_ENTITY, columns: undefined }
        : METRIC_ENTITY) as never,
    },
  });
}

describe("EntityCustomMetricTab 列绑定下拉（C8 6.3）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("选列保存：columnName 进 body；清空=表级 null", async () => {
    const wrapper = mountMetricTab();
    await flushPromises();

    await wrapper.find('[data-testid="add-custom-metric"]').trigger("click");
    const page = wrapper.vm as unknown as { form: { name: string; columnName: string | null } };
    page.form.name = "cnt_col";
    page.form.columnName = "order_amount";
    await wrapper.find('[data-testid="save-custom-metric"]').trigger("click");
    await flushPromises();
    expect(putTableCustomMetric).toHaveBeenCalledWith("t1", {
      name: "cnt_col",
      columnName: "order_amount",
      metricType: "AVERAGE",
      expression: null,
    });

    page.form.name = "cnt_table";
    page.form.columnName = null;
    // 首次保存成功后表单自动关闭，需重开再保存
    await wrapper.find('[data-testid="add-custom-metric"]').trigger("click");
    await wrapper.find('[data-testid="save-custom-metric"]').trigger("click");
    await flushPromises();
    expect(putTableCustomMetric).toHaveBeenLastCalledWith("t1", {
      name: "cnt_table",
      columnName: null,
      metricType: "AVERAGE",
      expression: null,
    });
  });

  it("空 columns 兜底：下拉无选项仍可表级保存", async () => {
    const wrapper = mountMetricTab(null);
    await flushPromises();

    await wrapper.find('[data-testid="add-custom-metric"]').trigger("click");
    expect(wrapper.find('[data-testid="metric-column-select"]').exists()).toBe(true);
    const page = wrapper.vm as unknown as { form: { name: string } };
    page.form.name = "cnt_all";
    await wrapper.find('[data-testid="save-custom-metric"]').trigger("click");
    await flushPromises();
    expect(putTableCustomMetric).toHaveBeenCalledWith("t1", {
      name: "cnt_all",
      columnName: null,
      metricType: "AVERAGE",
      expression: null,
    });
  });
});
