/**
 * 术语关系类型弹窗单元测试（C14 任务 8.2）
 *
 * 三场景：注册表列表（provider 标识/systemDefined 禁删/用量）/ 新建
 * 自定义类型调 create 通道 / 删除被用类型 409 停留提示。
 * Modal 内容 teleport 到 body，元素经 document.body 查询 + 原生事件驱动。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/governance/relationTypes", () => ({
  listRelationTypes: vi.fn(),
  createRelationType: vi.fn(),
  deleteRelationType: vi.fn(),
}));

vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: (error: unknown, fallback: string) =>
    (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? fallback,
}));

import {
  createRelationType,
  deleteRelationType,
  listRelationTypes,
} from "@/ontology/api/governance/relationTypes";
import TermRelationTypesDialog from "@/ontology/components/governance/TermRelationTypesDialog.vue";

const TYPES = [
  {
    id: "t1",
    code: "relatedTo",
    displayName: "相关",
    description: null,
    inverse: null,
    rdfPredicate: null,
    characteristics: {},
    provider: "system",
    systemDefined: true,
    usageCount: 7,
  },
  {
    id: "t2",
    code: "worksIn",
    displayName: "工作于",
    description: null,
    inverse: "hasWorker",
    rdfPredicate: null,
    characteristics: { symmetric: false },
    provider: "custom",
    systemDefined: false,
    usageCount: 3,
  },
];

function query(testId: string): HTMLElement {
  const el = document.body.querySelector(`[data-testid="${testId}"]`);
  expect(el, `element ${testId} 应渲染`).toBeTruthy();
  return el as HTMLElement;
}

async function clickBody(testId: string) {
  query(testId).click();
  await flushPromises();
  await flushPromises();
}

function fillInput(testId: string, value: string) {
  const input = query(testId).querySelector("input") as HTMLInputElement;
  input.value = value;
  input.dispatchEvent(new Event("input"));
}

async function mountDialog() {
  const wrapper = mount(TermRelationTypesDialog, {
    props: { open: false },
    attachTo: document.body,
  });
  await wrapper.setProps({ open: true });
  await flushPromises();
  await flushPromises();
  return wrapper;
}

describe("TermRelationTypesDialog 关系类型弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    vi.mocked(listRelationTypes).mockResolvedValue(TYPES as never);
  });

  it("列表渲染：provider 标识与用量；systemDefined 删除禁用", async () => {
    const wrapper = await mountDialog();
    const text = document.body.textContent ?? "";
    expect(text).toContain("相关");
    expect(text).toContain("worksIn");
    expect(text).toContain("system");
    expect(text).toContain("custom");
    expect(text).toContain("用量 7");

    expect(query("relation-type-delete-relatedTo").hasAttribute("disabled")).toBe(true);
    expect(query("relation-type-delete-worksIn").hasAttribute("disabled")).toBe(false);
    wrapper.unmount();
  });

  it("新建自定义类型：表单提交 create 通道（对称特征随行）", async () => {
    vi.mocked(createRelationType).mockResolvedValue(TYPES[1] as never);
    vi.mocked(listRelationTypes)
      .mockResolvedValueOnce(TYPES as never)
      .mockResolvedValue([...TYPES, TYPES[1]] as never);
    const wrapper = await mountDialog();

    fillInput("relation-type-code", "locatedIn");
    fillInput("relation-type-display", "位于");
    fillInput("relation-type-inverse", "hasLocation");
    await flushPromises();
    await clickBody("relation-type-create-button");

    expect(createRelationType).toHaveBeenCalledWith({
      code: "locatedIn",
      displayName: "位于",
      description: undefined,
      inverse: "hasLocation",
      rdfPredicate: undefined,
      characteristics: { symmetric: false },
    });
    wrapper.unmount();
  });

  it("新建必填校验：code/displayName 缺失阻断提交", async () => {
    const wrapper = await mountDialog();
    await clickBody("relation-type-create-button");

    expect(createRelationType).not.toHaveBeenCalled();
    expect(query("relation-type-error").textContent).toContain("必填");
    wrapper.unmount();
  });

  it("删除被用类型 409：停留提示后端明细", async () => {
    vi.mocked(deleteRelationType).mockRejectedValue({
      response: { data: { detail: "该类型仍有 3 条关系在用" } },
    });
    const wrapper = await mountDialog();

    await clickBody("relation-type-delete-worksIn");

    expect(deleteRelationType).toHaveBeenCalledWith("worksIn");
    expect(query("relation-type-error").textContent).toContain("关系在用");
    wrapper.unmount();
  });
});
