/**
 * 发起任务弹窗单元测试（C10-B1 5.7）：类型切换建议值区 / TagUpdate 映射 /
 * 提交契约（about entityLink + assignees + payload.newValue）。
 */

import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/collaboration/tasks", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/ontology/api/collaboration/tasks")>();
  return { ...original, createTask: vi.fn(), listTaskFormFields: vi.fn() };
});

vi.mock("@/framework/utils/feedback", async () => {
  const actual = await vi.importActual("@/framework/utils/feedback");
  return { ...actual };
});

import PeopleSelect from "@/components/common/feedback/people-select/PeopleSelect.vue";
import Select from "@/components/common/form/select/Select.vue";
import { createTask, listTaskFormFields } from "@/ontology/api/collaboration/tasks";
import RequestTaskDialog from "@/ontology/components/collaboration/RequestTaskDialog.vue";

function _mount(props?: Partial<{ entityType: string; defaultType: string }>) {
  return mount(RequestTaskDialog, {
    props: {
      open: true,
      entityType: props?.entityType ?? "table",
      entityFqn: "pg.crm.public.orders",
      defaultType: props?.defaultType,
    },
    attachTo: document.body,
  });
}

/** Modal footer 确认键按全文精确匹配（teleport 后扫 body） */
function findConfirmButton(label: string): HTMLElement {
  const button = Array.from(document.body.querySelectorAll("button")).find(
    (item) => item.textContent?.trim() === label
  );
  expect(button, `按钮「${label}」应渲染`).toBeTruthy();
  return button!;
}

describe("RequestTaskDialog 发起任务弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  it("缺省渲染描述更新建议值区；glossaryTerm 缺省术语审批类型", async () => {
    const wrapper = _mount();
    await flushPromises();
    expect(document.body.textContent).toContain("目标实体: table / pg.crm.public.orders");
    expect(document.body.querySelector('[data-testid="task-new-value-input"]')).toBeTruthy();
    wrapper.unmount();

    const termWrapper = _mount({ entityType: "glossaryTerm", defaultType: "GlossaryApproval" });
    await flushPromises();
    // Select 触发器显示选中类型「术语审批」（typeOptions 仅 glossaryTerm 含该项）
    expect(document.body.textContent).toContain("术语审批");
    termWrapper.unmount();
  });

  it("提交：about entityLink + payload.newValue + assignees 映射", async () => {
    vi.mocked(createTask).mockResolvedValueOnce({ id: "task-1" } as never);
    const wrapper = _mount();
    await flushPromises();

    const textarea = document.body.querySelector(
      '[data-testid="task-new-value-input"]'
    ) as HTMLTextAreaElement;
    textarea.value = "建议的新描述";
    textarea.dispatchEvent(new Event("input"));
    await flushPromises();

    // Select 组件以 update:modelValue 受控
    (wrapper.findComponent(Select) as unknown as VueWrapper).vm.$emit(
      "update:modelValue",
      "TagUpdate"
    );
    await flushPromises();
    // 切到 TagUpdate 后是标签输入（common Input 的 testid 落根 div，原生 input 是子元素）
    const tagsInput = document.body.querySelector(
      '[data-testid="task-tags-input"] input'
    ) as HTMLInputElement;
    tagsInput.value = "PII.Confidential, Tier.Core";
    tagsInput.dispatchEvent(new Event("input"));
    await flushPromises();

    // PeopleSelect 多选
    wrapper.findComponent(PeopleSelect).vm.$emit("update:modelValue", ["u1", "u2"]);
    wrapper.findComponent(PeopleSelect).vm.$emit(
      "change",
      ["u1", "u2"],
      [
        { id: "u1", name: "alice" },
        { id: "u2", name: "bob" },
      ]
    );
    await flushPromises();

    const confirmButton = findConfirmButton("发起任务");
    confirmButton.click();
    await flushPromises();
    await flushPromises();

    expect(vi.mocked(createTask)).toHaveBeenCalledTimes(1);
    const input = vi.mocked(createTask).mock.calls[0][0];
    expect(input.type).toBe("TagUpdate");
    expect(input.about).toBe("<#E::table::pg.crm.public.orders>");
    expect(input.payload).toEqual({
      newValue: { "PII.Confidential": "Confirmed", "Tier.Core": "Confirmed" },
    });
    expect(input.assignees).toEqual([
      { id: "u1", name: "alice" },
      { id: "u2", name: "bob" },
    ]);
    expect(wrapper.emitted("created")).toBeTruthy();
    expect(wrapper.emitted("update:open")?.at(-1)).toEqual([false]);
    wrapper.unmount();
  });

  it("提交失败呈现错误且不关弹窗", async () => {
    vi.mocked(createTask).mockRejectedValueOnce(new Error("目标实体不存在"));
    const wrapper = _mount();
    await flushPromises();
    findConfirmButton("发起任务").click();
    await flushPromises();
    await flushPromises();
    expect(document.body.textContent).toContain("目标实体不存在");
    expect(wrapper.emitted("update:open")).toBeUndefined();
    wrapper.unmount();
  });
});

describe("RequestTaskDialog 动态表单字段（IntakeForms 简化等价，组 3）", () => {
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
    {
      id: "f2",
      taskType: "Generic",
      name: "impact",
      label: "影响范围",
      control: "select",
      required: false,
      options: [
        { label: "高", value: "high" },
        { label: "低", value: "low" },
      ],
      sortOrder: 1,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  it("按类型拉取字段定义并按 control 渲染；未配置类型零动态区", async () => {
    vi.mocked(listTaskFormFields).mockResolvedValue(FIELDS as never);
    const wrapper = _mount({ defaultType: "Generic" });
    await flushPromises();
    await flushPromises();
    expect(listTaskFormFields).toHaveBeenCalledWith("Generic");
    expect(
      document.body.querySelector('[data-testid="task-form-field-reason"] textarea')
    ).toBeTruthy();
    expect(document.body.querySelector('[data-testid="task-form-field-impact"]')).toBeTruthy();
    wrapper.unmount();

    // 未配置字段的类型：不渲染动态区
    vi.mocked(listTaskFormFields).mockResolvedValue([]);
    const bare = _mount();
    await flushPromises();
    await flushPromises();
    expect(listTaskFormFields).toHaveBeenCalledWith("DescriptionUpdate");
    expect(document.body.querySelector('[data-testid^="task-form-field-"]')).toBeNull();
    bare.unmount();
  });

  it("必填校验：缺 reason 报错不提交", async () => {
    vi.mocked(listTaskFormFields).mockResolvedValue(FIELDS as never);
    vi.mocked(createTask).mockResolvedValueOnce({ id: "task-1" } as never);
    const wrapper = _mount({ defaultType: "Generic" });
    await flushPromises();
    await flushPromises();
    findConfirmButton("发起任务").click();
    await flushPromises();
    expect(document.body.textContent).toContain("请填写 变更原因");
    expect(vi.mocked(createTask)).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("提交体并入 payload.formValues（空值剔除）", async () => {
    vi.mocked(listTaskFormFields).mockResolvedValue(FIELDS as never);
    vi.mocked(createTask).mockResolvedValueOnce({ id: "task-1" } as never);
    const wrapper = _mount({ defaultType: "Generic" });
    await flushPromises();
    await flushPromises();
    const textarea = document.body.querySelector(
      '[data-testid="task-form-field-reason"] textarea'
    ) as HTMLTextAreaElement;
    textarea.value = "数据口径调整";
    textarea.dispatchEvent(new Event("input"));
    await flushPromises();
    findConfirmButton("发起任务").click();
    await flushPromises();
    await flushPromises();
    expect(vi.mocked(createTask)).toHaveBeenCalledTimes(1);
    const input = vi.mocked(createTask).mock.calls[0][0];
    expect(input.payload?.formValues).toEqual({ reason: "数据口径调整" });
    wrapper.unmount();
  });
});
