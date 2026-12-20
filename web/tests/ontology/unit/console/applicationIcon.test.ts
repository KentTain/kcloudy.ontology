/**
 * P3-A 应用图标三态渲染 + 编辑弹窗图标流 vitest
 *
 * 覆盖：iconFileId img 态（取流成功/失败回退内置键）、iconKey lucide 态、
 * 首字占位回退；编辑保存无条件 config 收口、清除后不残留 iconFileId、
 * 转正失败降级（仅内置键，不阻断保存）。
 */
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

const previewLibraryFile = vi.fn();
const listLibraries = vi.fn();
const moveTempFiles = vi.fn();
const uploadFile = vi.fn();
const updateOntologyApplication = vi.fn();
const updateOntologyApplicationConfig = vi.fn();

vi.mock("@/document/api/library/document", () => ({
  preview_library_file: (...args: unknown[]) => previewLibraryFile(...args),
}));
vi.mock("@/document/api/library/library", () => ({
  list_libraries: (...args: unknown[]) => listLibraries(...args),
}));
vi.mock("@/document/api/library/temp", () => ({
  move_temp_files: (...args: unknown[]) => moveTempFiles(...args),
}));
vi.mock("@/document/api/library/upload", () => ({
  upload_file: (...args: unknown[]) => uploadFile(...args),
}));
vi.mock("@/ontology/api/governance/workspaceApplications", () => ({
  updateOntologyApplication: (...args: unknown[]) => updateOntologyApplication(...args),
  updateOntologyApplicationConfig: (...args: unknown[]) => updateOntologyApplicationConfig(...args),
}));
vi.mock("vue-sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
}));
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: "/ontology/console/applications", query: {} }),
  RouterLink: { template: "<a><slot /></a>" },
  onBeforeRouteLeave: vi.fn(),
  onBeforeRouteUpdate: vi.fn(),
}));

import ApplicationIcon from "@/ontology/components/ontology-console/applications/ApplicationIcon.vue";
import CreateApplicationDialog from "@/ontology/components/ontology-console/applications/CreateApplicationDialog.vue";

const APP = {
  id: "app-1",
  name: "crm",
  displayName: "CRM 应用",
  description: "客户域本体",
  config: {
    productDomains: [],
    metadataSources: [],
    linkedGlossaries: [],
    iconKey: null,
    iconFileId: "doc-42",
  },
  createdAt: null,
  updatedAt: null,
};

describe("ApplicationIcon 三态渲染", () => {
  beforeEach(() => {
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:mock-icon"),
      revokeObjectURL: vi.fn(),
    });
    previewLibraryFile.mockReset();
  });

  it("iconFileId 命中：取流渲染 img", async () => {
    previewLibraryFile.mockResolvedValue(new Blob(["x"], { type: "image/png" }));
    const wrapper = mount(ApplicationIcon, { props: { name: "风控", iconFileId: "doc-42" } });
    await flushPromises();
    expect(previewLibraryFile).toHaveBeenCalledWith({ document_id: "doc-42" }, expect.anything());
    expect(wrapper.find("img").exists()).toBe(true);
  });

  it("iconFileId 取流失败：回退内置键 lucide 图标", async () => {
    previewLibraryFile.mockRejectedValue(new Error("gone"));
    const wrapper = mount(ApplicationIcon, {
      props: { name: "风控", icon: "Boxes", iconFileId: "doc-42" },
    });
    await flushPromises();
    expect(wrapper.find("img").exists()).toBe(false);
    expect(wrapper.find("svg").exists()).toBe(true);
  });

  it("仅内置键：渲染 lucide 图标", () => {
    const wrapper = mount(ApplicationIcon, { props: { name: "风控", icon: "Boxes" } });
    expect(wrapper.find("svg").exists()).toBe(true);
    expect(previewLibraryFile).not.toHaveBeenCalled();
  });

  it("内置键非法：回退首字占位", () => {
    const wrapper = mount(ApplicationIcon, { props: { name: "风控", icon: "NoSuchIcon" } });
    expect(wrapper.find("svg").exists()).toBe(false);
    expect(wrapper.text()).toContain("风");
  });
});

describe("CreateApplicationDialog 图标流", () => {
  beforeEach(() => {
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:mock-icon"),
      revokeObjectURL: vi.fn(),
    });
    previewLibraryFile.mockReset().mockRejectedValue(new Error("skip"));
    listLibraries.mockReset().mockResolvedValue({ data: [{ id: "lib-1", type: "personal" }] });
    moveTempFiles.mockReset();
    uploadFile.mockReset();
    updateOntologyApplication.mockReset().mockResolvedValue({ ...APP });
    updateOntologyApplicationConfig.mockReset().mockResolvedValue({ ...APP });
  });

  function mountDialog() {
    return mount(CreateApplicationDialog, {
      attachTo: document.body,
      props: { open: true, application: APP as never },
    });
  }

  function form(): HTMLElement {
    return document.querySelector("form")!;
  }

  it("编辑保存：config 无条件收口（保留已转正 iconFileId）", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    form().dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(updateOntologyApplication).toHaveBeenCalled();
    // eslint-disable-next-line no-console
    expect(updateOntologyApplicationConfig).toHaveBeenCalledWith(
      "crm",
      expect.objectContaining({ iconKey: null, iconFileId: "doc-42" })
    );
    expect(wrapper.emitted("update:open")?.[0]).toEqual([false]);
    wrapper.unmount();
    document.body.innerHTML = "";
  });

  it("清除图标后保存：config 不残留 iconFileId（验收 2）", async () => {
    const wrapper = mountDialog();
    await flushPromises();
    document.querySelector<HTMLElement>('[data-testid="application-icon-clear"]')!.click();
    await flushPromises();
    form().dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(updateOntologyApplicationConfig).toHaveBeenCalledWith(
      "crm",
      expect.objectContaining({ iconKey: null, iconFileId: null })
    );
    wrapper.unmount();
    document.body.innerHTML = "";
  });

  it("转正失败：降级仅内置键仍保存成功（验收 1 失败不转正）", async () => {
    uploadFile.mockResolvedValue({ id: "temp-9", name: "icon.png" });
    moveTempFiles.mockRejectedValue(new Error("个人文档库缺失"));
    const wrapper = mountDialog();
    await flushPromises();
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    const file = new File(["png"], "icon.png", { type: "image/png" });
    Object.defineProperty(input, "files", { value: [file] });
    input.dispatchEvent(new Event("change"));
    await flushPromises();
    expect(uploadFile).toHaveBeenCalled();
    form().dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(moveTempFiles).toHaveBeenCalled();
    // 上传成功即撤下已转正引用，转正失败后 config.iconFileId 不残留旧值
    expect(updateOntologyApplicationConfig).toHaveBeenCalledWith(
      "crm",
      expect.objectContaining({ iconKey: null, iconFileId: null })
    );
    expect(wrapper.emitted("update:open")?.[0]).toEqual([false]);
    wrapper.unmount();
  });
});
