/**
 * 文档库文件选取弹窗单元测试（缺口④）：库列表加载（temp 库排除）、
 * 扩展名白名单过滤、选取 emit select 并关闭。Modal teleport 到 body，
 * 经 document.body 查询（entityImportDialog 先例）。
 */

import type { VueWrapper } from "@vue/test-utils";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const listLibraries = vi.fn();
const listLibraryDocuments = vi.fn();

vi.mock("@/document/api/library/library", () => ({
  list_libraries: (...args: unknown[]) => listLibraries(...args),
}));
vi.mock("@/document/api/library/document", () => ({
  list_library_documents: (...args: unknown[]) => listLibraryDocuments(...args),
}));
vi.mock("@/framework/utils/feedback", () => ({
  getErrorMessage: (_error: unknown, fallback: string) => fallback,
  notifyError: vi.fn(),
}));

import LibraryFilePickerDialog from "@/components/common/upload/LibraryFilePickerDialog.vue";

const LIBRARIES = [
  { id: "lib-personal", name: "我的个人文档库", type: "personal" },
  { id: "lib-temp", name: "临时文件库", type: "temp" },
  { id: "lib-team", name: "团队库", type: "team" },
];

function document_(id: string, name: string) {
  return {
    id,
    name,
    document_type: name.split(".").pop() ?? "",
  };
}

let wrapper: VueWrapper | null = null;

function mountPicker(accept: string[] = [".csv"]) {
  wrapper = mount(LibraryFilePickerDialog, {
    props: { modelValue: true, accept },
    attachTo: document.body,
  });
  return wrapper;
}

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

describe("LibraryFilePickerDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    listLibraries.mockResolvedValue({ data: LIBRARIES });
  });

  afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.body.innerHTML = "";
  });

  it("打开加载库列表（temp 库排除）并默认选中首个库加载文件", async () => {
    listLibraryDocuments.mockResolvedValue({ data: [document_("d-1", "terms.csv")] });
    const current = mountPicker();
    await flushPromises();
    await flushPromises();

    expect(listLibraries).toHaveBeenCalledTimes(1);
    expect(query("library-option-lib-personal")).toBeTruthy();
    expect(document.body.querySelector('[data-testid="library-option-lib-temp"]')).toBeNull();
    expect(listLibraryDocuments).toHaveBeenCalledWith({
      library_id: "lib-personal",
      keyword: null,
      page: 1,
      page_size: 50,
    });
    // data-testid 落在 radio input 上（textContent 恒空），文件名查列表容器
    expect(query("library-file-list").textContent).toContain("terms.csv");
    current.unmount();
  });

  it("扩展名白名单过滤：非白名单文件不出现，全部不匹配时空态提示", async () => {
    listLibraryDocuments.mockResolvedValue({
      data: [document_("d-1", "report.docx"), document_("d-2", "terms.csv")],
    });
    const current = mountPicker();
    await flushPromises();
    await flushPromises();

    expect(document.body.querySelector('[data-testid="library-file-d-1"]')).toBeNull();
    expect(query("library-file-d-2")).toBeTruthy();

    listLibraryDocuments.mockResolvedValue({ data: [document_("d-3", "photo.png")] });
    await clickBody("library-file-search");
    expect(query("library-file-empty").textContent).toContain(".csv");
    current.unmount();
  });

  it("选取：emit select（documentId/libraryId/name）并关闭弹窗", async () => {
    listLibraryDocuments.mockResolvedValue({ data: [document_("d-2", "terms.csv")] });
    const current = mountPicker();
    await flushPromises();
    await flushPromises();

    expect(query("library-file-confirm").hasAttribute("disabled")).toBe(true);

    await clickBody("library-file-d-2");
    expect(query("library-file-confirm").hasAttribute("disabled")).toBe(false);

    await clickBody("library-file-confirm");
    expect(current.emitted("select")).toEqual([
      [{ documentId: "d-2", libraryId: "lib-personal", name: "terms.csv" }],
    ]);
    expect(current.emitted("update:modelValue")?.at(-1)).toEqual([false]);
  });
});
