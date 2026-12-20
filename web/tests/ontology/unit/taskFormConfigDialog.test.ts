/**
 * 任务表单字段配置弹窗单元测试（C10 余项 B1 尾巴·IntakeForms 简化等价，组 3）：
 * 按类型加载列表、新增字段提交体（select 选项逗号串 → {label,value}）、删除行。
 */

import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/collaboration/tasks", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/ontology/api/collaboration/tasks")>();
  return {
    ...original,
    listTaskFormFields: vi.fn(),
    createTaskFormField: vi.fn(),
    deleteTaskFormField: vi.fn(),
  };
});

vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

import Select from "@/components/common/form/select/Select.vue";
import {
  createTaskFormField,
  deleteTaskFormField,
  listTaskFormFields,
} from "@/ontology/api/collaboration/tasks";
import TaskFormConfigDialog from "@/ontology/components/collaboration/TaskFormConfigDialog.vue";

const FIELDS = [
  {
    id: "f1",
    taskType: "Generic",
    name: "reason",
    label: "变更原因",
    control: "textarea",
    required: true,
    options: [],
    sortOrder: 0,
  },
];

function bodyInput(testId: string): HTMLInputElement {
  const input = document.body.querySelector<HTMLInputElement>(`[data-testid="${testId}"] input`);
  expect(input, `输入框 ${testId} 应渲染`).toBeTruthy();
  return input!;
}

async function fillBodyInput(testId: string, value: string) {
  const input = bodyInput(testId);
  input.value = value;
  input.dispatchEvent(new Event("input"));
  await flushPromises();
}

function findFooterButton(label: string): HTMLElement {
  const button = Array.from(document.body.querySelectorAll("button")).find(
    (item) => item.textContent?.trim() === label
  );
  expect(button, `按钮「${label}」应渲染`).toBeTruthy();
  return button!;
}

function mountDialog() {
  return mount(TaskFormConfigDialog, {
    props: { open: true },
    attachTo: document.body,
  });
}

describe("TaskFormConfigDialog 表单字段配置弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    vi.mocked(listTaskFormFields).mockResolvedValue(FIELDS as never);
  });

  it("打开即按缺省类型加载并渲染字段行", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    await flushPromises();
    expect(listTaskFormFields).toHaveBeenCalledWith("Generic");
    const row = document.body.querySelector('[data-testid="form-field-row-f1"]');
    expect(row?.textContent).toContain("变更原因");
    expect(row?.textContent).toContain("reason");
    wrapper.unmount();
  });

  it("必填校验：缺键名/标签不提交", async () => {
    vi.mocked(createTaskFormField).mockResolvedValue(FIELDS[0] as never);
    const wrapper = mountDialog();
    await flushPromises();
    await flushPromises();
    findFooterButton("添加字段").click();
    await flushPromises();
    expect(document.body.textContent).toContain("字段键名与标签");
    expect(vi.mocked(createTaskFormField)).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("新增 select 字段：选项逗号串转 {label,value}，成功后重拉列表", async () => {
    vi.mocked(createTaskFormField).mockResolvedValue(FIELDS[0] as never);
    const wrapper = mountDialog();
    await flushPromises();
    await flushPromises();
    await fillBodyInput("form-field-name-input", "impact");
    await fillBodyInput("form-field-label-input", "影响范围");
    // 控件 Select 是弹窗内第二个（第一个为任务类型）
    const selects = wrapper.findAllComponents(Select);
    expect(selects.length).toBeGreaterThanOrEqual(2);
    (selects[1] as unknown as VueWrapper).vm.$emit("update:modelValue", "select");
    await flushPromises();
    await fillBodyInput("form-field-options-input", "高, 低");
    findFooterButton("添加字段").click();
    await flushPromises();
    await flushPromises();
    expect(vi.mocked(createTaskFormField)).toHaveBeenCalledWith({
      taskType: "Generic",
      name: "impact",
      label: "影响范围",
      control: "select",
      required: false,
      options: [
        { label: "高", value: "高" },
        { label: "低", value: "低" },
      ],
      sortOrder: 0,
    });
    expect(listTaskFormFields).toHaveBeenCalledTimes(2); // 初始 + 添加后重拉
    wrapper.unmount();
  });

  it("删除行调 deleteTaskFormField 并重拉", async () => {
    vi.mocked(deleteTaskFormField).mockResolvedValue(undefined as never);
    const wrapper = mountDialog();
    await flushPromises();
    await flushPromises();
    const deleteButton = document.body.querySelector<HTMLButtonElement>(
      '[data-testid="form-field-delete-f1"]'
    );
    expect(deleteButton).toBeTruthy();
    deleteButton!.click();
    await flushPromises();
    await flushPromises();
    expect(vi.mocked(deleteTaskFormField)).toHaveBeenCalledWith("f1");
    expect(listTaskFormFields).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });
});
