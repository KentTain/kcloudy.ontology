/**
 * EntityImport 通用 CSV 导入对话框测试（C2 5.3/5.5）：
 * dryRun 预检错误逐行展示且不落库（正式导入禁用，可重选文件重试）、
 * 预检通过后正式导入展示统计并 emit imported、未传 rootFqn 需输入。
 * Modal 走 Radix Portal：attachTo(document.body) + flushPromises 后从
 * document.body 查询（jsdom 测试法，同 pipelineOpsDialog）。
 */

import type { VueWrapper } from "@vue/test-utils";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import EntityImportDialog from "@/ontology/components/common/EntityImportDialog.vue";

const importEntityCsv = vi.fn();

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  importEntityCsv: (...args: unknown[]) => importEntityCsv(...args),
}));

vi.mock("@/framework/utils/feedback", () => ({
  getErrorMessage: (error: unknown, fallback: string) =>
    (error as { response?: { data?: { message?: string } } })?.response?.data?.message ?? fallback,
}));

const CSV = "name,parent\nA,\nB,A\n";

let wrapper: VueWrapper | null = null;

function mountDialog(props: Record<string, unknown> = {}) {
  wrapper = mount(EntityImportDialog, {
    props: { modelValue: true, entityType: "glossary", collection: "glossaries", ...props },
    attachTo: document.body,
  });
  return wrapper;
}

function body() {
  return document.body;
}

function query(testId: string): HTMLElement {
  const el = body().querySelector(`[data-testid="${testId}"]`);
  expect(el, `element ${testId} 应渲染`).toBeTruthy();
  return el as HTMLElement;
}

async function clickBody(testId: string) {
  query(testId).click();
  await flushPromises();
  await flushPromises();
}

async function fillTextarea(text: string) {
  const textarea = query("csv-import-textarea") as HTMLTextAreaElement;
  textarea.value = text;
  textarea.dispatchEvent(new Event("input"));
  await flushPromises();
  await flushPromises();
}

describe("EntityImportDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.body.innerHTML = "";
  });

  it("dryRun 预检错误逐行展示、不落库且正式导入禁用；重选文件可重试", async () => {
    importEntityCsv.mockRejectedValueOnce({
      response: { data: { errors: [{ row: 3, error: "父术语不存在: X" }] } },
    });
    mountDialog({ rootFqn: "biz" });
    await flushPromises();

    await fillTextarea(CSV);
    await clickBody("csv-import-precheck");

    expect(importEntityCsv).toHaveBeenCalledTimes(1);
    expect(importEntityCsv).toHaveBeenCalledWith("glossaries", "biz", CSV, true);
    const errors = query("csv-import-errors");
    expect(errors.textContent).toContain("第 3 行");
    expect(errors.textContent).toContain("父术语不存在: X");
    expect(query("csv-import-commit").hasAttribute("disabled")).toBe(true);

    // 重选文件（无错误内容）后预检重置为通过路径
    importEntityCsv.mockResolvedValueOnce({ dryRun: true, created: 2, updated: 0, errors: [] });
    await fillTextarea("name\nA\n");
    await clickBody("csv-import-precheck");

    expect(query("csv-import-precheck-passed").textContent).toContain("将创建 2");
    expect(query("csv-import-commit").hasAttribute("disabled")).toBe(false);
  });

  it("预检通过后正式导入展示统计并 emit imported", async () => {
    importEntityCsv
      .mockResolvedValueOnce({ dryRun: true, created: 2, updated: 1, errors: [] })
      .mockResolvedValueOnce({ dryRun: false, created: 2, updated: 1, errors: [] });
    const current = mountDialog({ rootFqn: "biz" });
    await flushPromises();

    await fillTextarea(CSV);
    await clickBody("csv-import-precheck");
    await clickBody("csv-import-commit");

    expect(importEntityCsv).toHaveBeenLastCalledWith("glossaries", "biz", CSV, false);
    expect(query("csv-import-success").textContent).toContain("创建 2");
    expect(query("csv-import-success").textContent).toContain("更新 1");
    expect(current.emitted("imported")).toHaveLength(1);
  });

  it("未传 rootFqn 时要求输入目标根 FQN 才可预检", async () => {
    mountDialog();
    await flushPromises();

    const rootInput = query("csv-import-root-fqn").querySelector("input") as HTMLInputElement;
    await fillTextarea(CSV);
    expect(query("csv-import-precheck").hasAttribute("disabled")).toBe(true);

    rootInput.value = "biz";
    rootInput.dispatchEvent(new Event("input"));
    await flushPromises();
    await flushPromises();
    expect(query("csv-import-precheck").hasAttribute("disabled")).toBe(false);
  });
});
