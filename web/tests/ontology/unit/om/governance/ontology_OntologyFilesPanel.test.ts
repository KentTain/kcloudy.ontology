/**
 * 本体文件库（T19）单元测试：
 * 面板——挂载拉工件列表渲染行（名称/类型/格式徽标/版本/时间）、权限门禁
 * （artifact:write 控制上传/删除，查看/历史/下载只读可用）、删除走 messageBox、
 * 下载走 Blob 信封、空态；表单弹窗——内容必填拦截、新建提交 create、
 * 编辑拉全量回填并携 expectedVersion；历史弹窗——打开拉历史、查看版本内容、
 * 下载指定版本。
 */
import { DOMWrapper, flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { MessageBoxOptions } from "@/components";

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() } }));

const hasPermission = vi.fn(() => true);
vi.mock("@/framework/stores", () => ({
  useUserStore: () => ({ hasPermission }),
}));

let messageBoxOptions: MessageBoxOptions | null = null;
vi.mock("@/ontology/composables/useMessageBox", () => ({
  useMessageBox: () => ({
    value: {
      open: (options: MessageBoxOptions) => {
        messageBoxOptions = options;
      },
    },
  }),
}));

vi.mock("@/ontology/api/governance/workspaceArtifacts", () => ({
  listWorkspaceArtifacts: vi.fn(),
  createWorkspaceArtifact: vi.fn(),
  getWorkspaceArtifact: vi.fn(),
  updateWorkspaceArtifact: vi.fn(),
  deleteWorkspaceArtifact: vi.fn(),
  listWorkspaceArtifactHistory: vi.fn(),
  getWorkspaceArtifactVersion: vi.fn(),
  downloadWorkspaceArtifact: vi.fn(),
  saveArtifactDownload: vi.fn(),
}));

// UniversalSelect stub（同 T18 先例：两键同 stub 覆盖统一入口消费）
vi.mock("@/components/common/form/universal-select/UniversalSelect.vue", async () => {
  const { defineComponent } = await import("vue");
  const UniversalSelectStub = defineComponent({
    name: "UniversalSelect",
    props: {
      modelValue: { type: null, default: null },
      options: { type: Array, default: () => [] },
      multiple: { type: Boolean, default: false },
      disabled: { type: Boolean, default: false },
      clearable: { type: Boolean, default: false },
      placeholder: { type: String, default: "" },
      labelKey: { type: String, default: "label" },
      valueKey: { type: String, default: "value" },
    },
    emits: ["update:modelValue"],
    template: '<div data-testid="universal-select-stub" />',
  });
  return { default: UniversalSelectStub, UniversalSelect: UniversalSelectStub };
});

import { toast } from "vue-sonner";

import {
  createWorkspaceArtifact,
  deleteWorkspaceArtifact,
  downloadWorkspaceArtifact,
  getWorkspaceArtifact,
  getWorkspaceArtifactVersion,
  listWorkspaceArtifactHistory,
  listWorkspaceArtifacts,
  saveArtifactDownload,
  updateWorkspaceArtifact,
  type WorkspaceArtifact,
} from "@/ontology/api/governance/workspaceArtifacts";
import OntologyFileFormDialog from "@/ontology/components/om/governance/ontology/OntologyFileFormDialog.vue";
import OntologyFileHistoryDialog from "@/ontology/components/om/governance/ontology/OntologyFileHistoryDialog.vue";
import OntologyFilesPanel from "@/ontology/components/om/governance/ontology/OntologyFilesPanel.vue";

// jsdom 未实现 Blob URL：saveArtifactDownload 下载链路须桩化
URL.createObjectURL = vi.fn(() => "blob:mock");
URL.revokeObjectURL = vi.fn();

const ARTIFACT: WorkspaceArtifact = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  name: "订单本体",
  artifactType: "ONTOLOGY",
  format: "TURTLE",
  version: 2,
  content: null,
  updatedAt: "2026-10-14T00:00:00+00:00",
};

function mountPanel() {
  return mount(OntologyFilesPanel, {
    global: {
      stubs: {
        OntologyFileFormDialog: true,
        OntologyFileHistoryDialog: true,
        Teleport: true,
      },
    },
  });
}

describe("OntologyFilesPanel 文件库面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    messageBoxOptions = null;
    hasPermission.mockReturnValue(true);
    vi.mocked(listWorkspaceArtifacts).mockResolvedValue([ARTIFACT]);
  });

  it("挂载拉工件列表并渲染行", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    const rows = wrapper.findAll('[data-testid="artifact-table"] tbody tr');
    expect(rows).toHaveLength(1);
    expect(rows[0]!.text()).toContain("订单本体");
    expect(rows[0]!.text()).toContain("ONTOLOGY");
    expect(rows[0]!.text()).toContain("TURTLE");
    expect(rows[0]!.text()).toContain("v2");
  });

  it("canWrite=false 隐藏上传与删除，只读操作保留", async () => {
    hasPermission.mockReturnValue(false);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="artifact-create"]').exists()).toBe(false);
    const row = wrapper.findAll('[data-testid="artifact-table"] tbody tr')[0]!;
    const buttonTexts = row.findAll("button").map((button) => button.text());
    expect(buttonTexts).toEqual(["查看", "历史", "下载"]);
  });

  it("删除走 messageBox 确认后调用 API 并刷新", async () => {
    vi.mocked(deleteWorkspaceArtifact).mockResolvedValue({ deleted: ARTIFACT.id });
    const wrapper = mountPanel();
    await flushPromises();

    const deleteButton = wrapper
      .findAll('[data-testid="artifact-table"] tbody tr')[0]!
      .findAll("button")
      .find((button) => button.text() === "删除")!;
    await deleteButton.trigger("click");
    expect(messageBoxOptions).not.toBeNull();
    expect(messageBoxOptions!.title).toBe("确认删除");

    messageBoxOptions!.beforeClose?.("confirm", () => {});
    await flushPromises();
    expect(deleteWorkspaceArtifact).toHaveBeenCalledWith(ARTIFACT.id);
    expect(listWorkspaceArtifacts).toHaveBeenCalledTimes(2);
  });

  it("下载走 Blob 信封", async () => {
    vi.mocked(downloadWorkspaceArtifact).mockResolvedValue({
      fileName: "订单本体.ttl",
      mediaType: "text/turtle",
      content: "<a> <b> <c> .",
    });
    const wrapper = mountPanel();
    await flushPromises();

    const downloadButton = wrapper
      .findAll('[data-testid="artifact-table"] tbody tr')[0]!
      .findAll("button")
      .find((button) => button.text() === "下载")!;
    await downloadButton.trigger("click");
    await flushPromises();

    expect(downloadWorkspaceArtifact).toHaveBeenCalledWith(ARTIFACT.id);
    // saveArtifactDownload 已 mock：断言下载载荷透传（Blob 组装为其实现细节）
    expect(saveArtifactDownload).toHaveBeenCalledWith({
      fileName: "订单本体.ttl",
      mediaType: "text/turtle",
      content: "<a> <b> <c> .",
    });
  });

  it("空数据显示空态文案", async () => {
    vi.mocked(listWorkspaceArtifacts).mockResolvedValue([]);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="artifact-table"]').text()).toContain("暂无文件");
  });
});

describe("OntologyFileFormDialog 表单弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    hasPermission.mockReturnValue(true);
    vi.mocked(createWorkspaceArtifact).mockResolvedValue(ARTIFACT);
    vi.mocked(updateWorkspaceArtifact).mockResolvedValue(ARTIFACT);
  });

  async function mountDialog() {
    const wrapper = mount(OntologyFileFormDialog, { attachTo: document.body });
    await flushPromises();
    return wrapper;
  }

  it("内容为空时提交被拦截", async () => {
    const wrapper = await mountDialog();
    await (wrapper.vm as { openCreateDialog: () => Promise<void> }).openCreateDialog();
    await flushPromises();

    const formElement = document.body.querySelector("form")!;
    const submitButton = Array.from(formElement.querySelectorAll("button")).find(
      (button) => button.textContent?.trim() === "保存"
    ) as HTMLButtonElement;
    await new DOMWrapper(submitButton).trigger("click");
    // vee-validate 异步校验链完成晚于微任务冲刷，轮询等待校验消息出现
    await vi.waitFor(() => {
      if (!document.body.textContent?.includes("源文件内容必填")) {
        throw new Error("校验消息未出现");
      }
    });

    expect(createWorkspaceArtifact).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("新建提交 create（空名转 null）", async () => {
    const wrapper = await mountDialog();
    await (wrapper.vm as { openCreateDialog: () => Promise<void> }).openCreateDialog();
    await flushPromises();

    const formElement = document.body.querySelector("form")!;
    const nameInput = formElement.querySelector("input") as HTMLInputElement;
    await new DOMWrapper(nameInput).setValue("订单本体");
    const textarea = formElement.querySelector("textarea") as HTMLTextAreaElement;
    await new DOMWrapper(textarea).setValue("<a> <b> <c> .");
    const submitButton = Array.from(formElement.querySelectorAll("button")).find(
      (button) => button.textContent?.trim() === "保存"
    ) as HTMLButtonElement;
    await new DOMWrapper(submitButton).trigger("click");
    await vi.waitFor(() => {
      if (!vi.mocked(createWorkspaceArtifact).mock.calls.length) {
        throw new Error("create 未提交");
      }
    });

    expect(createWorkspaceArtifact).toHaveBeenCalledWith({
      name: "订单本体",
      artifactType: "ONTOLOGY",
      format: "TURTLE",
      content: "<a> <b> <c> .",
    });
    expect(toast.success).toHaveBeenCalled();
    wrapper.unmount();
  });

  it("编辑拉全量回填并携 expectedVersion", async () => {
    vi.mocked(getWorkspaceArtifact).mockResolvedValue({
      ...ARTIFACT,
      content: "<a> <b> <c> .",
    });
    const wrapper = await mountDialog();
    await (
      wrapper.vm as { openEditDialog: (t: WorkspaceArtifact) => Promise<void> }
    ).openEditDialog(ARTIFACT);
    await flushPromises();

    expect(getWorkspaceArtifact).toHaveBeenCalledWith(ARTIFACT.id);
    const formElement = document.body.querySelector("form")!;
    const textarea = formElement.querySelector("textarea") as HTMLTextAreaElement;
    expect(textarea.value).toBe("<a> <b> <c> .");
    await new DOMWrapper(textarea).setValue("<a/>");
    const submitButton = Array.from(formElement.querySelectorAll("button")).find(
      (button) => button.textContent?.trim() === "保存"
    ) as HTMLButtonElement;
    await new DOMWrapper(submitButton).trigger("click");
    await vi.waitFor(() => {
      if (!vi.mocked(updateWorkspaceArtifact).mock.calls.length) {
        throw new Error("update 未提交");
      }
    });

    expect(updateWorkspaceArtifact).toHaveBeenCalledWith(ARTIFACT.id, {
      name: "订单本体",
      artifactType: "ONTOLOGY",
      format: "TURTLE",
      content: "<a/>",
      expectedVersion: 2,
    });
    wrapper.unmount();
  });
});

describe("OntologyFileHistoryDialog 版本历史弹窗", () => {
  const VERSIONS = [
    {
      artifactId: ARTIFACT.id,
      version: 1,
      format: "TURTLE" as const,
      updatedAt: "2026-10-13T00:00:00+00:00",
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    hasPermission.mockReturnValue(true);
    vi.mocked(listWorkspaceArtifactHistory).mockResolvedValue(VERSIONS);
    vi.mocked(getWorkspaceArtifactVersion).mockResolvedValue({
      ...VERSIONS[0]!,
      content: "<old> <p> <o> .",
    });
  });

  async function openDialog() {
    const wrapper = mount(OntologyFileHistoryDialog, { attachTo: document.body });
    await (wrapper.vm as { openDialog: (t: WorkspaceArtifact) => Promise<void> }).openDialog(
      ARTIFACT
    );
    await flushPromises();
    return wrapper;
  }

  it("打开拉历史列表", async () => {
    const wrapper = await openDialog();

    expect(listWorkspaceArtifactHistory).toHaveBeenCalledWith(ARTIFACT.id);
    const rows = document.body.querySelectorAll('[data-testid="artifact-history-table"] tbody tr');
    expect(rows).toHaveLength(1);
    expect(rows[0]!.textContent).toContain("v1");
    wrapper.unmount();
  });

  it("查看版本内容", async () => {
    const wrapper = await openDialog();

    const viewButton = Array.from(
      document.body.querySelectorAll('[data-testid="artifact-history-table"] tbody tr button')
    ).find((button) => button.textContent?.trim() === "查看") as HTMLButtonElement;
    await new DOMWrapper(viewButton).trigger("click");
    await flushPromises();

    expect(getWorkspaceArtifactVersion).toHaveBeenCalledWith(ARTIFACT.id, 1);
    expect(
      document.body.querySelector('[data-testid="artifact-version-content"]')?.textContent
    ).toContain("<old> <p> <o> .");
    wrapper.unmount();
  });

  it("下载指定版本", async () => {
    vi.mocked(downloadWorkspaceArtifact).mockResolvedValue({
      fileName: "订单本体.ttl",
      mediaType: "text/turtle",
      content: "<old> <p> <o> .",
    });
    const wrapper = await openDialog();

    const downloadButton = Array.from(
      document.body.querySelectorAll('[data-testid="artifact-history-table"] tbody tr button')
    ).find((button) => button.textContent?.trim() === "下载") as HTMLButtonElement;
    await new DOMWrapper(downloadButton).trigger("click");
    await flushPromises();

    expect(downloadWorkspaceArtifact).toHaveBeenCalledWith(ARTIFACT.id, 1);
    expect(saveArtifactDownload).toHaveBeenCalled();
    wrapper.unmount();
  });
});
