/**
 * EntityImportDialog 资产登记链测试（缺口④）：本地文件选择旁路上传临时
 * 区（不阻塞预检）→ 正式导入成功后转正个人文档库（upload→import→move
 * 调用序、成功横幅含留档提示）；导入失败不转正；从文档库选取下载读文本
 * 进既有导入链（不再留档）。Modal/嵌套 Modal 均 teleport 到 body。
 */

import type { VueWrapper } from "@vue/test-utils";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const importEntityCsv = vi.fn();
const uploadFile = vi.fn();
const listLibraries = vi.fn();
const moveTempFiles = vi.fn();
const listLibraryDocuments = vi.fn();
const downloadLibraryFile = vi.fn();

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  importEntityCsv: (...args: unknown[]) => importEntityCsv(...args),
}));
vi.mock("@/document/api/library/upload", () => ({
  upload_file: (...args: unknown[]) => uploadFile(...args),
}));
vi.mock("@/document/api/library/library", () => ({
  list_libraries: (...args: unknown[]) => listLibraries(...args),
}));
vi.mock("@/document/api/library/temp", () => ({
  move_temp_files: (...args: unknown[]) => moveTempFiles(...args),
}));
vi.mock("@/document/api/library/document", () => ({
  list_library_documents: (...args: unknown[]) => listLibraryDocuments(...args),
  download_library_file: (...args: unknown[]) => downloadLibraryFile(...args),
}));
vi.mock("@/framework/utils/feedback", () => ({
  getErrorMessage: (error: unknown, fallback: string) =>
    (error as { response?: { data?: { message?: string } } })?.response?.data?.message ?? fallback,
}));

import EntityImportDialog from "@/ontology/components/common/EntityImportDialog.vue";

const CSV = "name,parent\nA,\n";
const FILE = new File([CSV], "terms.csv", { type: "text/csv" });

let wrapper: VueWrapper | null = null;

function mountDialog() {
  wrapper = mount(EntityImportDialog, {
    props: { modelValue: true, entityType: "glossary", collection: "glossaries", rootFqn: "biz" },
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

/** 选择本地文件：happy-dom 下注入 files 后派发 change（FileReader 异步读） */
async function pickLocalFile() {
  const input = query("csv-import-file") as HTMLInputElement;
  Object.defineProperty(input, "files", { value: [FILE] });
  input.dispatchEvent(new Event("change"));
  await flushPromises();
  await flushPromises();
}

describe("EntityImportDialog 资产登记链（缺口④）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    uploadFile.mockResolvedValue({ id: "f-1", name: "terms.csv" });
    listLibraries.mockResolvedValue({
      data: [{ id: "lib-personal", name: "我的个人文档库", type: "personal" }],
    });
    moveTempFiles.mockResolvedValue([]);
  });

  afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    document.body.innerHTML = "";
  });

  it("本地文件：upload → 预检 → 导入成功 → move 转正，横幅含留档提示", async () => {
    importEntityCsv
      .mockResolvedValueOnce({ dryRun: true, created: 1, updated: 0, errors: [] })
      .mockResolvedValueOnce({ dryRun: false, created: 1, updated: 0, errors: [] });
    mountDialog();
    await flushPromises();

    await pickLocalFile();
    await vi.waitFor(() => {
      if (uploadFile.mock.calls.length === 0) throw new Error("upload_file 未被调用");
    });
    // 本地读文本进粘贴框，预检不受留档在途影响
    await clickBody("csv-import-precheck");
    expect(importEntityCsv).toHaveBeenLastCalledWith("glossaries", "biz", CSV, true);

    await clickBody("csv-import-commit");
    expect(query("csv-import-success").textContent).toContain("已留档个人文档库");
    expect(moveTempFiles).toHaveBeenCalledWith({
      file_ids: ["f-1"],
      target_library_id: "lib-personal",
    });
    // 调用序：上传临时区先于正式导入先于转正
    const [uploadOrder, importOrder, moveOrder] = [
      uploadFile.mock.invocationCallOrder[0],
      importEntityCsv.mock.invocationCallOrder[1],
      moveTempFiles.mock.invocationCallOrder[0],
    ];
    expect(uploadOrder).toBeLessThan(importOrder);
    expect(importOrder).toBeLessThan(moveOrder);
  });

  it("导入失败不转正（temp 留由每日清理兜底）", async () => {
    importEntityCsv
      .mockResolvedValueOnce({ dryRun: true, created: 1, updated: 0, errors: [] })
      .mockRejectedValueOnce({ response: { data: { errors: [{ row: 2, error: "格式错误" }] } } });
    mountDialog();
    await flushPromises();

    await pickLocalFile();
    await vi.waitFor(() => {
      if (uploadFile.mock.calls.length === 0) throw new Error("upload_file 未被调用");
    });
    await clickBody("csv-import-precheck");
    await clickBody("csv-import-commit");

    expect(query("csv-import-errors").textContent).toContain("格式错误");
    expect(moveTempFiles).not.toHaveBeenCalled();
  });

  it("从文档库选取：下载读文本进导入链，不再上传留档", async () => {
    listLibraryDocuments.mockResolvedValue({ data: [{ id: "d-2", name: "terms.csv" }] });
    downloadLibraryFile.mockResolvedValue(new Blob([CSV]));
    importEntityCsv.mockResolvedValue({ dryRun: true, created: 1, updated: 0, errors: [] });
    mountDialog();
    await flushPromises();

    await clickBody("csv-import-library-button");
    await clickBody("library-file-d-2");
    await clickBody("library-file-confirm");

    expect(downloadLibraryFile).toHaveBeenCalledWith({ document_id: "d-2" });
    // download → blob.text() 异步链跨 flush 轮次，轮询按钮文本回填
    await vi.waitFor(() => {
      if (!(query("csv-import-file-button").textContent ?? "").includes("terms.csv")) {
        throw new Error("文件名未回填");
      }
    });
    await clickBody("csv-import-precheck");
    expect(importEntityCsv).toHaveBeenLastCalledWith("glossaries", "biz", CSV, true);
    // 文档库来源已在库：未触发上传留档
    expect(uploadFile).not.toHaveBeenCalled();
  });
});
