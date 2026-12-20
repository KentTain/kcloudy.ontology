/**
 * 版本发布流（T20）单元测试：
 * 面板——挂载拉发布列表渲染行（版本/状态徽标/三元数）、状态驱动操作显隐
 * （审核仅 SNAPSHOT、发布仅 APPROVED、回滚仅 PUBLISHED）、权限门禁
 * （release:write 控制创建/审核/发布/回滚/删除，Diff/下载只读可用）、
 * 删除走 messageBox、下载走 Blob 信封、发布与回滚调 API 刷新、diff 弹窗
 * 渲染新增/移除三元组与截断提示；创建弹窗——版本号必填拦截、提交载荷
 * （notes 空→null）；审核弹窗——审核人必填拦截、提交载荷、打开显示目标版本。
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
  saveArtifactDownload: vi.fn(),
}));

vi.mock("@/ontology/api/governance/workspaceReleases", () => ({
  listWorkspaceReleases: vi.fn(),
  createWorkspaceRelease: vi.fn(),
  getWorkspaceRelease: vi.fn(),
  deleteWorkspaceRelease: vi.fn(),
  downloadWorkspaceRelease: vi.fn(),
  diffWorkspaceRelease: vi.fn(),
  validateWorkspaceRelease: vi.fn(),
  approveWorkspaceRelease: vi.fn(),
  publishWorkspaceRelease: vi.fn(),
  rollbackWorkspaceRelease: vi.fn(),
}));

import { toast } from "vue-sonner";

import { saveArtifactDownload } from "@/ontology/api/governance/workspaceArtifacts";
import {
  approveWorkspaceRelease,
  createWorkspaceRelease,
  deleteWorkspaceRelease,
  diffWorkspaceRelease,
  downloadWorkspaceRelease,
  listWorkspaceReleases,
  publishWorkspaceRelease,
  rollbackWorkspaceRelease,
  type WorkspaceRelease,
} from "@/ontology/api/governance/workspaceReleases";
import OntologyReleaseApproveDialog from "@/ontology/components/om/governance/ontology/OntologyReleaseApproveDialog.vue";
import OntologyReleaseCreateDialog from "@/ontology/components/om/governance/ontology/OntologyReleaseCreateDialog.vue";
import OntologyReleasesPanel from "@/ontology/components/om/governance/ontology/OntologyReleasesPanel.vue";

const SNAPSHOT_RELEASE: WorkspaceRelease = {
  id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  version: "v1.0",
  status: "SNAPSHOT",
  createdAt: "2026-10-14T00:00:00+00:00",
  notes: "首发快照",
  tripleCount: 42,
};

const APPROVED_RELEASE: WorkspaceRelease = {
  id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
  version: "v1.1",
  status: "APPROVED",
  createdAt: "2026-10-14T01:00:00+00:00",
  notes: null,
  tripleCount: 50,
};

function mountPanel() {
  // 内联 diff Dialog 经 DialogPortal teleport 到 body：不 stub Teleport（会吞内容），
  // attachTo body 后从 document.body 查询
  return mount(OntologyReleasesPanel, {
    attachTo: document.body,
    global: {
      stubs: {
        OntologyReleaseCreateDialog: true,
        OntologyReleaseApproveDialog: true,
      },
    },
  });
}

describe("OntologyReleasesPanel 发布面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    messageBoxOptions = null;
    hasPermission.mockReturnValue(true);
    vi.mocked(listWorkspaceReleases).mockResolvedValue([SNAPSHOT_RELEASE, APPROVED_RELEASE]);
  });

  it("挂载拉发布列表并渲染行", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    const rows = wrapper.findAll('[data-testid="release-table"] tbody tr');
    expect(rows).toHaveLength(2);
    expect(rows[0]!.text()).toContain("v1.0");
    expect(rows[0]!.text()).toContain("快照");
    expect(rows[0]!.text()).toContain("42");
    expect(rows[1]!.text()).toContain("已审核");
  });

  it("操作按钮按状态显隐（审核仅快照、发布仅已审核）", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    const rows = wrapper.findAll('[data-testid="release-table"] tbody tr');
    const firstButtons = rows[0]!.findAll("button").map((button) => button.text());
    expect(firstButtons).toContain("审核");
    expect(firstButtons).not.toContain("发布");
    expect(firstButtons).not.toContain("回滚");

    const secondButtons = rows[1]!.findAll("button").map((button) => button.text());
    expect(secondButtons).toContain("发布");
    expect(secondButtons).not.toContain("审核");
  });

  it("canWrite=false 隐藏全部写操作，Diff/下载只读可用", async () => {
    hasPermission.mockReturnValue(false);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="release-create"]').exists()).toBe(false);
    const row = wrapper.findAll('[data-testid="release-table"] tbody tr')[0]!;
    const buttonTexts = row.findAll("button").map((button) => button.text());
    expect(buttonTexts).toEqual(["Diff", "下载"]);
  });

  it("发布调 API 并刷新列表", async () => {
    vi.mocked(publishWorkspaceRelease).mockResolvedValue({
      ...APPROVED_RELEASE,
      status: "PUBLISHED",
    });
    const wrapper = mountPanel();
    await flushPromises();

    const publishButton = wrapper
      .findAll('[data-testid="release-table"] tbody tr')[1]!
      .findAll("button")
      .find((button) => button.text() === "发布")!;
    await publishButton.trigger("click");
    await flushPromises();

    expect(publishWorkspaceRelease).toHaveBeenCalledWith(APPROVED_RELEASE.id);
    expect(listWorkspaceReleases).toHaveBeenCalledTimes(2);
    expect(toast.success).toHaveBeenCalled();
  });

  it("回滚调 API 并刷新列表", async () => {
    const published: WorkspaceRelease = { ...APPROVED_RELEASE, status: "PUBLISHED" };
    vi.mocked(listWorkspaceReleases).mockResolvedValue([published]);
    vi.mocked(rollbackWorkspaceRelease).mockResolvedValue({
      ...published,
      status: "ROLLED_BACK",
    });
    const wrapper = mountPanel();
    await flushPromises();

    const rollbackButton = wrapper
      .findAll('[data-testid="release-table"] tbody tr')[0]!
      .findAll("button")
      .find((button) => button.text() === "回滚")!;
    await rollbackButton.trigger("click");
    await flushPromises();

    expect(rollbackWorkspaceRelease).toHaveBeenCalledWith(published.id);
    expect(toast.success).toHaveBeenCalled();
  });

  it("删除走 messageBox 确认后调用 API 并刷新", async () => {
    vi.mocked(deleteWorkspaceRelease).mockResolvedValue({ deleted: SNAPSHOT_RELEASE.id });
    const wrapper = mountPanel();
    await flushPromises();

    const deleteButton = wrapper
      .findAll('[data-testid="release-table"] tbody tr')[0]!
      .findAll("button")
      .find((button) => button.text() === "删除")!;
    await deleteButton.trigger("click");
    expect(messageBoxOptions).not.toBeNull();
    expect(messageBoxOptions!.title).toBe("确认删除");

    messageBoxOptions!.beforeClose?.("confirm", () => {});
    await flushPromises();
    expect(deleteWorkspaceRelease).toHaveBeenCalledWith(SNAPSHOT_RELEASE.id);
    expect(listWorkspaceReleases).toHaveBeenCalledTimes(2);
  });

  it("下载走 Blob 信封", async () => {
    vi.mocked(downloadWorkspaceRelease).mockResolvedValue({
      fileName: "ontology-release-v1.0-bbbbbbbb.ttl",
      mediaType: "text/turtle",
      content: "<a> <b> <c> .",
    });
    const wrapper = mountPanel();
    await flushPromises();

    const downloadButton = wrapper
      .findAll('[data-testid="release-table"] tbody tr')[0]!
      .findAll("button")
      .find((button) => button.text() === "下载")!;
    await downloadButton.trigger("click");
    await flushPromises();

    expect(downloadWorkspaceRelease).toHaveBeenCalledWith(SNAPSHOT_RELEASE.id);
    expect(saveArtifactDownload).toHaveBeenCalledWith({
      fileName: "ontology-release-v1.0-bbbbbbbb.ttl",
      mediaType: "text/turtle",
      content: "<a> <b> <c> .",
    });
  });

  it("diff 弹窗渲染新增/移除三元组与截断提示", async () => {
    vi.mocked(diffWorkspaceRelease).mockResolvedValue({
      releaseId: SNAPSHOT_RELEASE.id,
      added: [
        {
          s: { type: "uri", value: "https://kcloudy.ai/ontology/resource/x" },
          p: { type: "uri", value: "http://www.w3.org/1999/02/22-rdf-syntax-ns#type" },
          o: { type: "uri", value: "https://kcloudy.ai/ontology/Concept" },
        },
      ],
      removed: [
        {
          s: { type: "uri", value: "https://kcloudy.ai/ontology/resource/y" },
          p: { type: "uri", value: "https://kcloudy.ai/ontology/label" },
          o: { type: "literal", value: "旧标签" },
        },
      ],
      addedReturned: 1,
      removedReturned: 1,
      truncated: true,
    });
    const wrapper = mountPanel();
    await flushPromises();

    const diffButton = wrapper
      .findAll('[data-testid="release-table"] tbody tr')[0]!
      .findAll("button")
      .find((button) => button.text() === "Diff")!;
    await diffButton.trigger("click");
    await flushPromises();

    expect(diffWorkspaceRelease).toHaveBeenCalledWith(SNAPSHOT_RELEASE.id);
    expect(
      document.body.querySelector('[data-testid="release-diff-added"]')?.textContent
    ).toContain("resource/x");
    expect(
      document.body.querySelector('[data-testid="release-diff-removed"]')?.textContent
    ).toContain("旧标签");
    expect(document.body.textContent).toContain("已达上限截断");
    wrapper.unmount();
  });

  it("空数据显示空态文案", async () => {
    vi.mocked(listWorkspaceReleases).mockResolvedValue([]);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="release-table"]').text()).toContain("暂无版本快照");
  });
});

describe("OntologyReleaseCreateDialog 创建快照弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(createWorkspaceRelease).mockResolvedValue(SNAPSHOT_RELEASE);
  });

  async function openDialog() {
    const wrapper = mount(OntologyReleaseCreateDialog, { attachTo: document.body });
    await (wrapper.vm as { openDialog: () => Promise<void> }).openDialog();
    await flushPromises();
    return wrapper;
  }

  function submitButton(): DOMWrapper<HTMLButtonElement> {
    const formElement = document.body.querySelector("form")!;
    const button = Array.from(formElement.querySelectorAll("button")).find(
      (item) => item.textContent?.trim() === "创建快照"
    ) as HTMLButtonElement;
    return new DOMWrapper(button);
  }

  it("版本号为空时提交被拦截", async () => {
    const wrapper = await openDialog();

    await submitButton().trigger("click");
    await vi.waitFor(() => {
      if (!document.body.textContent?.includes("版本号必填")) {
        throw new Error("校验消息未出现");
      }
    });

    expect(createWorkspaceRelease).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("提交创建载荷（notes 空转 null）", async () => {
    const wrapper = await openDialog();

    const formElement = document.body.querySelector("form")!;
    const versionInput = formElement.querySelector("input") as HTMLInputElement;
    await new DOMWrapper(versionInput).setValue("v2.0");
    await submitButton().trigger("click");
    await vi.waitFor(() => {
      if (!vi.mocked(createWorkspaceRelease).mock.calls.length) {
        throw new Error("create 未提交");
      }
    });

    expect(createWorkspaceRelease).toHaveBeenCalledWith({ version: "v2.0", notes: null });
    expect(toast.success).toHaveBeenCalled();
    wrapper.unmount();
  });
});

describe("OntologyReleaseApproveDialog 审核弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(approveWorkspaceRelease).mockResolvedValue({
      ...SNAPSHOT_RELEASE,
      status: "APPROVED",
    });
  });

  async function openDialog() {
    const wrapper = mount(OntologyReleaseApproveDialog, { attachTo: document.body });
    await (wrapper.vm as { openDialog: (t: WorkspaceRelease) => Promise<void> }).openDialog(
      SNAPSHOT_RELEASE
    );
    await flushPromises();
    return wrapper;
  }

  function submitButton(): DOMWrapper<HTMLButtonElement> {
    const formElement = document.body.querySelector("form")!;
    const button = Array.from(formElement.querySelectorAll("button")).find(
      (item) => item.textContent?.trim() === "通过审核"
    ) as HTMLButtonElement;
    return new DOMWrapper(button);
  }

  it("打开显示目标版本摘要", async () => {
    const wrapper = await openDialog();

    expect(document.body.textContent).toContain("v1.0");
    expect(document.body.textContent).toContain("首发快照");
    wrapper.unmount();
  });

  it("审核人为空时提交被拦截", async () => {
    const wrapper = await openDialog();

    await submitButton().trigger("click");
    await vi.waitFor(() => {
      if (!document.body.textContent?.includes("审核人必填")) {
        throw new Error("校验消息未出现");
      }
    });

    expect(approveWorkspaceRelease).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("提交审核载荷（comment 空转 null）", async () => {
    const wrapper = await openDialog();

    const formElement = document.body.querySelector("form")!;
    const reviewerInput = formElement.querySelector("input") as HTMLInputElement;
    await new DOMWrapper(reviewerInput).setValue("张三");
    await submitButton().trigger("click");
    await vi.waitFor(() => {
      if (!vi.mocked(approveWorkspaceRelease).mock.calls.length) {
        throw new Error("approve 未提交");
      }
    });

    expect(approveWorkspaceRelease).toHaveBeenCalledWith(SNAPSHOT_RELEASE.id, {
      reviewer: "张三",
      comment: null,
    });
    expect(toast.success).toHaveBeenCalled();
    wrapper.unmount();
  });
});
