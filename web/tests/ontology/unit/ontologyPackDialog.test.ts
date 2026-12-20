/**
 * 本体包弹窗单元测试（C14 任务 8.1）
 *
 * 三场景：内置包清单渲染（术语/关系统计）/ 安装成功调 install 通道 /
 * 目标术语表同名 409 冲突停留提示。Modal 内容 teleport 到 body，元素
 * 经 document.body 查询 + 原生事件驱动（entityImportDialog 先例）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/governance/ontologyPacks", () => ({
  listOntologyPacks: vi.fn(),
  installOntologyPack: vi.fn(),
  uploadOntologyPack: vi.fn(),
}));

vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: (error: unknown, fallback: string) =>
    (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? fallback,
}));

import { notifySuccess } from "@/framework/utils/feedback";
import { installOntologyPack, listOntologyPacks } from "@/ontology/api/governance/ontologyPacks";
import OntologyPackDialog from "@/ontology/components/governance/OntologyPackDialog.vue";

const PACK = {
  name: "hr-open",
  displayName: "HR Open 本体包",
  description: "人力资源核心概念",
  termCount: 15,
  relationCount: 5,
};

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

async function mountDialog() {
  const wrapper = mount(OntologyPackDialog, {
    props: { open: false },
    attachTo: document.body,
  });
  await wrapper.setProps({ open: true });
  await flushPromises();
  await flushPromises();
  return wrapper;
}

describe("OntologyPackDialog 本体包弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    vi.mocked(listOntologyPacks).mockResolvedValue([PACK]);
  });

  it("清单渲染：包名/描述与术语/关系统计", async () => {
    const wrapper = await mountDialog();
    expect(listOntologyPacks).toHaveBeenCalledTimes(1);
    const text = document.body.textContent ?? "";
    expect(text).toContain("HR Open 本体包");
    expect(text).toContain("人力资源核心概念");
    expect(text).toContain("术语 15 / 关系 5");
    wrapper.unmount();
  });

  it("安装成功：调 install 通道并提示统计结果", async () => {
    vi.mocked(installOntologyPack).mockResolvedValue({
      glossary: "hr-open",
      termsCreated: 15,
      relationsCreated: 5,
    });
    const wrapper = await mountDialog();

    await clickBody("pack-install-button");

    expect(installOntologyPack).toHaveBeenCalledWith("hr-open", undefined);
    expect(notifySuccess).toHaveBeenCalledWith(expect.stringContaining("已安装 hr-open"));
    wrapper.unmount();
  });

  it("自定义目标术语表随 install 提交", async () => {
    vi.mocked(installOntologyPack).mockResolvedValue({
      glossary: "custom",
      termsCreated: 15,
      relationsCreated: 5,
    });
    const wrapper = await mountDialog();

    const input = query("pack-target-glossary").querySelector("input") as HTMLInputElement;
    input.value = "custom";
    input.dispatchEvent(new Event("input"));
    await flushPromises();
    await clickBody("pack-install-button");

    expect(installOntologyPack).toHaveBeenCalledWith("hr-open", "custom");
    wrapper.unmount();
  });

  it("同名 409 冲突：停留弹窗展示冲突明细", async () => {
    vi.mocked(installOntologyPack).mockRejectedValue({
      response: { data: { detail: "术语表已存在: hr-open" } },
    });
    const wrapper = await mountDialog();

    await clickBody("pack-install-button");

    expect(query("pack-install-error").textContent).toContain("术语表已存在");
    wrapper.unmount();
  });
});
