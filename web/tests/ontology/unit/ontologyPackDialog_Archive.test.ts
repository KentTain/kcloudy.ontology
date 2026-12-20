/**
 * OntologyPackDialog 资产登记链测试（缺口④）：上传页签本地文件读入 +
 * 旁路上传临时区、正式导入成功后转正个人文档库（toast 含留档提示）、
 * 从文档库选取下载读文本（不再留档）。
 */

import type { VueWrapper } from "@vue/test-utils";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const listOntologyPacks = vi.fn();
const uploadOntologyPack = vi.fn();
const notifySuccess = vi.fn();
const uploadFile = vi.fn();
const listLibraries = vi.fn();
const moveTempFiles = vi.fn();
const listLibraryDocuments = vi.fn();
const downloadLibraryFile = vi.fn();

vi.mock("@/ontology/api/governance/ontologyPacks", () => ({
  listOntologyPacks: (...args: unknown[]) => listOntologyPacks(...args),
  installOntologyPack: vi.fn(),
  uploadOntologyPack: (...args: unknown[]) => uploadOntologyPack(...args),
}));
vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: (...args: unknown[]) => notifySuccess(...args),
  notifyError: vi.fn(),
  getErrorMessage: (error: unknown, fallback: string) =>
    (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? fallback,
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

import OntologyPackDialog from "@/ontology/components/governance/OntologyPackDialog.vue";

const PACK_JSON = JSON.stringify({ name: "custom-pack", terms: [] });
const FILE = new File([PACK_JSON], "custom-pack.json", { type: "application/json" });

let wrapper: VueWrapper | null = null;

async function mountDialog() {
  wrapper = mount(OntologyPackDialog, {
    props: { open: false },
    attachTo: document.body,
  });
  await wrapper.setProps({ open: true });
  await flushPromises();
  await flushPromises();
  // 切到上传页签（reka-ui TabsTrigger 激活事件是 mousedown，click 不触发）
  const uploadTab = [...document.body.querySelectorAll("[role='tab']")].find((el) =>
    (el.textContent ?? "").includes("上传 JSON")
  ) as HTMLElement | undefined;
  uploadTab?.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
  await flushPromises();
  await flushPromises();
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

async function pickLocalFile() {
  const input = query("pack-upload-file") as HTMLInputElement;
  Object.defineProperty(input, "files", { value: [FILE] });
  input.dispatchEvent(new Event("change"));
  await flushPromises();
  await flushPromises();
}

describe("OntologyPackDialog 资产登记链（缺口④）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    listOntologyPacks.mockResolvedValue([]);
    uploadFile.mockResolvedValue({ id: "f-1", name: "custom-pack.json" });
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

  it("本地文件：读入粘贴框 + 旁路上传临时区，导入成功后转正（toast 含留档）", async () => {
    uploadOntologyPack.mockResolvedValue({
      glossary: "custom-pack",
      termsCreated: 3,
      relationsCreated: 1,
    });
    await mountDialog();

    await pickLocalFile();
    await vi.waitFor(() => {
      if (uploadFile.mock.calls.length === 0) throw new Error("upload_file 未被调用");
    });
    const textarea = query("pack-upload-json") as HTMLTextAreaElement;
    expect(textarea.value).toContain("custom-pack");

    await clickBody("pack-import-button");
    await vi.waitFor(() => {
      if (moveTempFiles.mock.calls.length === 0) throw new Error("move_temp_files 未被调用");
    });
    expect(moveTempFiles).toHaveBeenCalledWith({
      file_ids: ["f-1"],
      target_library_id: "lib-personal",
    });
    expect(uploadOntologyPack).toHaveBeenCalledWith({ name: "custom-pack", terms: [] }, false);
    expect(notifySuccess).toHaveBeenCalledWith(expect.stringContaining("原件已留档个人文档库"));
  });

  it("导入失败不转正", async () => {
    uploadOntologyPack.mockRejectedValue({
      response: { data: { detail: "术语表已存在: custom-pack" } },
    });
    await mountDialog();

    await pickLocalFile();
    await vi.waitFor(() => {
      if (uploadFile.mock.calls.length === 0) throw new Error("upload_file 未被调用");
    });
    await clickBody("pack-import-button");

    expect(query("pack-upload-error").textContent).toContain("术语表已存在");
    expect(moveTempFiles).not.toHaveBeenCalled();
  });

  it("从文档库选取：下载读文本进粘贴框，不再上传留档", async () => {
    listLibraryDocuments.mockResolvedValue({ data: [{ id: "d-9", name: "custom-pack.json" }] });
    downloadLibraryFile.mockResolvedValue(new Blob([PACK_JSON]));
    uploadOntologyPack.mockResolvedValue({
      glossary: "custom-pack",
      termsCreated: 0,
      relationsCreated: 0,
    });
    await mountDialog();

    await clickBody("pack-library-button");
    await clickBody("library-file-d-9");
    await clickBody("library-file-confirm");

    expect(downloadLibraryFile).toHaveBeenCalledWith({ document_id: "d-9" });
    // 下载→FileReader 异步链跨 flush 轮次，且嵌套弹窗开合会短暂回退默认页签，
    // 轮询等待读取完成并拉回上传页签
    await vi.waitFor(() => {
      const textarea = document.body.querySelector(
        '[data-testid="pack-upload-json"]'
      ) as HTMLTextAreaElement | null;
      if (!textarea?.value.includes("custom-pack")) {
        throw new Error("JSON 未回填上传页签");
      }
    });
    expect(uploadFile).not.toHaveBeenCalled();
  });
});
