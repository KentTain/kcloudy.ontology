/**
 * Profiler 配置结构化弹窗单元测试（C10 余项 B4，组 5）
 * 打开回填 / 结构化字段（enabled/profileSample/列勾选）覆盖合并源码 JSON / 源码非法拦截
 * Modal teleport 到 body：attachTo + body 选择器 + 冒泡原生事件（RequestTaskDialog 先例）
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/framework/utils/feedback", () => ({
  getErrorMessage: vi.fn((_e: unknown, fallback: string) => fallback),
  notifyError: vi.fn(),
  notifySuccess: vi.fn(),
  confirmAction: vi.fn(async () => true),
}));

import ProfilerConfigDialog from "@/ontology/components/detail/ProfilerConfigDialog.vue";

const COLUMNS = ["amount", "status", "created_at"];

function mountDialog(config: Record<string, unknown> | null) {
  return mount(ProfilerConfigDialog, {
    props: { open: true, config, columns: COLUMNS },
    attachTo: document.body,
  });
}

/** Modal footer 按钮按全文精确匹配（teleport 后扫 body） */
function findFooterButton(text: string): HTMLButtonElement | undefined {
  return Array.from(document.body.querySelectorAll("button")).find(
    (button) => button.textContent?.trim() === text
  );
}

function bodyQ(selector: string): HTMLElement | null {
  return document.body.querySelector(selector);
}

function clickBody(selector: string) {
  bodyQ(selector)?.dispatchEvent(new Event("click", { bubbles: true }));
}

/** reka-ui Switch/Checkbox 状态经 data-state 断言（checked/unchecked） */
function stateOf(selector: string): string | null {
  return bodyQ(selector)?.getAttribute("data-state") ?? null;
}

describe("ProfilerConfigDialog 结构化配置（C10 余项 B4，组 5）", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
  });

  it("打开时回填结构化字段（enabled/profileSample/列勾选）", async () => {
    const wrapper = mountDialog({
      enabled: false,
      profileSample: 75,
      excludeColumns: ["amount"],
      includeColumns: ["status"],
      profileQuery: "SELECT 1",
    });
    await flushPromises();

    expect(stateOf('[data-testid="config-enabled"] [role="switch"]')).toBe("unchecked");
    const sampleInput = bodyQ('[data-testid="config-profile-sample"] input');
    expect((sampleInput as HTMLInputElement)?.value).toBe("75");
    expect(stateOf('[data-testid="config-column-exclude-amount"] [role="checkbox"]')).toBe(
      "checked"
    );
    expect(stateOf('[data-testid="config-column-include-status"] [role="checkbox"]')).toBe(
      "checked"
    );
    expect(stateOf('[data-testid="config-column-exclude-status"] [role="checkbox"]')).toBe(
      "unchecked"
    );
    wrapper.unmount();
  });

  it("勾选排除列提交：结构化字段覆盖合并进源码 JSON，未知键保留", async () => {
    const wrapper = mountDialog({
      enabled: true,
      profileSample: 50,
      profileQuery: "SELECT 1",
      extraKey: "keep",
    });
    await flushPromises();

    clickBody('[data-testid="config-column-exclude-amount"] [role="checkbox"]');
    await flushPromises();
    const sampleInput = bodyQ('[data-testid="config-profile-sample"] input') as HTMLInputElement;
    sampleInput.value = "";
    sampleInput.dispatchEvent(new Event("input", { bubbles: true }));
    await flushPromises();
    findFooterButton("保存")?.dispatchEvent(new Event("click", { bubbles: true }));
    await flushPromises();

    const emitted = wrapper.emitted("saved");
    expect(emitted).toHaveLength(1);
    expect(emitted![0][0]).toEqual({
      profileQuery: "SELECT 1",
      extraKey: "keep",
      enabled: true,
      excludeColumns: ["amount"],
      includeColumns: [],
    });
    wrapper.unmount();
  });

  it("「源码」折叠区改非法 JSON 时保存拦截并提示，合法修改作为合并基底", async () => {
    const wrapper = mountDialog({ enabled: true, excludeColumns: ["status"] });
    await flushPromises();

    clickBody('[data-testid="config-source-toggle"]');
    await flushPromises();
    const textarea = bodyQ('[data-testid="config-source-text"]') as HTMLTextAreaElement | null;
    expect(textarea).toBeTruthy();

    textarea!.value = "{ not json";
    textarea!.dispatchEvent(new Event("input", { bubbles: true }));
    await flushPromises();
    findFooterButton("保存")?.dispatchEvent(new Event("click", { bubbles: true }));
    await flushPromises();
    expect(wrapper.emitted("saved")).toBeUndefined();
    expect(bodyQ('[data-testid="config-source-error"]')?.textContent).toContain("合法 JSON");

    textarea!.value = '{"profileQuery":"SELECT 2"}';
    textarea!.dispatchEvent(new Event("input", { bubbles: true }));
    await flushPromises();
    findFooterButton("保存")?.dispatchEvent(new Event("click", { bubbles: true }));
    await flushPromises();
    const emitted = wrapper.emitted("saved");
    expect(emitted).toHaveLength(1);
    expect(emitted![0][0]).toEqual({
      profileQuery: "SELECT 2",
      enabled: true,
      excludeColumns: ["status"],
      includeColumns: [],
    });
    wrapper.unmount();
  });

  it("取消关闭不发保存", async () => {
    const wrapper = mountDialog({ enabled: true });
    await flushPromises();
    findFooterButton("取消")?.dispatchEvent(new Event("click", { bubbles: true }));
    await flushPromises();
    expect(wrapper.emitted("saved")).toBeUndefined();
    expect(wrapper.emitted("update:open")).toHaveLength(1);
    expect(wrapper.emitted("update:open")![0][0]).toBe(false);
    wrapper.unmount();
  });
});
