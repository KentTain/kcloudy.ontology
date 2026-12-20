/**
 * 映射治理前端批 B6 单测：
 * - 状态语义单表与表单选项收敛、已采纳编辑默认评审中
 * - MappingReviewDialog 采纳意见可选/驳回意见必填与提交契约
 * - MappingDetailDrawer 各分区渲染、来源字段缺失提示、修订历史展开
 * - SemanticMappingPanel 行操作按 canWrite 与状态裁剪、状态徽标单表渲染
 *
 * reka-ui Dialog/Sheet 经 Portal 传送到 body：挂载 attachTo 后从 document.body 查询
 * （AddServiceDialog 先例同律）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, ref } from "vue";

const mocks = vi.hoisted(() => ({
  reviewMapping: vi.fn(),
  getDetail: vi.fn(),
  listMappings: vi.fn(),
  deleteMapping: vi.fn(),
  listRevisions: vi.fn(async () => []),
  updateMapping: vi.fn(async () => ({ ...MAPPING })),
  listProperties: vi.fn(),
  userHasPermission: vi.fn(() => true),
}));

vi.mock("@/ontology/api/governance/workspaceMappings", () => ({
  reviewWorkspaceMapping: mocks.reviewMapping,
  getWorkspaceMappingDetail: mocks.getDetail,
  listWorkspaceMappings: mocks.listMappings,
  deleteWorkspaceMapping: mocks.deleteMapping,
  listWorkspaceMappingRevisions: mocks.listRevisions,
  updateWorkspaceMapping: mocks.updateMapping,
}));

vi.mock("@/ontology/api/governance/workspaceModel", () => ({
  listWorkspaceProperties: mocks.listProperties,
}));

vi.mock("@/framework/stores", () => ({
  useUserStore: () => ({
    hasPermission: (code: string) => mocks.userHasPermission(code),
  }),
}));

vi.mock("vue-sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

import MappingDetailDrawer from "@/ontology/components/om/governance/ontology/MappingDetailDrawer.vue";
import MappingReviewDialog from "@/ontology/components/om/governance/ontology/MappingReviewDialog.vue";
import { MAPPING_STATUS_META, MAPPING_STATUS_OPTIONS } from "@/ontology/components/om/governance/ontology/mappingStatusMeta";
import SemanticMappingFormDialog from "@/ontology/components/om/governance/ontology/SemanticMappingFormDialog.vue";
import SemanticMappingPanel from "@/ontology/components/om/governance/ontology/SemanticMappingPanel.vue";
import type { MappingStatus } from "@/ontology/api/governance/workspaceMappings";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";
import type { WorkspaceProperty } from "@/ontology/api/governance/workspaceModel";

const MAPPING = {
  id: "m-1",
  sourceField: "pg.shop.orders.total",
  targetProperty: "http://kcloudy.ai/ontology/p1",
  targetPropertyId: "p1",
  sourceType: null,
  confidence: 0.85,
  status: "REVIEW" as MappingStatus,
  version: 2,
  updatedAt: "2026-12-08T00:00:00+00:00",
  createdBy: null,
  createdAt: null,
  reviewedBy: null,
  reviewedAt: null,
  reviewComment: null,
};

const PROPERTY = {
  id: "p1",
  uri: MAPPING.targetProperty,
  label: "总金额",
  name: "total_amount",
} as WorkspaceProperty;

const DETAIL = {
  ...MAPPING,
  targetPropertyInfo: {
    uri: MAPPING.targetProperty,
    label: "总金额",
    domain: ["订单域"],
    range: ["xsd:decimal"],
  },
  sourceFieldCheck: {
    kind: "COLUMN",
    fqn: "pg.shop.orders",
    column: "total",
    sourceFieldMissing: false,
    hint: null,
  },
  revisions: [
    {
      id: "r2",
      mappingId: MAPPING.id,
      revisionNo: 2,
      action: "review",
      version: 2,
      operatorId: "u1",
      comment: "口径正确",
      snapshot: { id: MAPPING.id, status: "REVIEW" },
      createdAt: "2026-12-08T01:00:00+00:00",
    },
    {
      id: "r1",
      mappingId: MAPPING.id,
      revisionNo: 1,
      action: "create",
      version: 1,
      operatorId: "system",
      comment: null,
      snapshot: { id: MAPPING.id, status: "DRAFT" },
      createdAt: "2026-12-07T01:00:00+00:00",
    },
  ],
};

function bodyText() {
  return document.body.textContent ?? "";
}

beforeEach(() => {
  vi.clearAllMocks();
  document.body.innerHTML = "";
  mocks.userHasPermission.mockReturnValue(true);
  mocks.listMappings.mockResolvedValue([MAPPING]);
  mocks.listProperties.mockResolvedValue([PROPERTY]);
  mocks.reviewMapping.mockResolvedValue({ ...MAPPING, status: "ACCEPTED" });
  mocks.getDetail.mockResolvedValue(DETAIL);
});

afterEach(() => {
  document.body.innerHTML = "";
});

describe("映射状态语义单表与表单选项收敛", () => {
  it("状态单表四态齐全且徽标 tone 语义正确", () => {
    expect(Object.keys(MAPPING_STATUS_META)).toEqual(["DRAFT", "REVIEW", "ACCEPTED", "REJECTED"]);
    expect(MAPPING_STATUS_META.REVIEW.tone).toBe("warning");
    expect(MAPPING_STATUS_META.ACCEPTED.tone).toBe("success");
    expect(MAPPING_STATUS_META.REJECTED.tone).toBe("destructive");
    expect(MAPPING_STATUS_OPTIONS.map((option) => option.value)).toEqual([
      "DRAFT",
      "REVIEW",
      "ACCEPTED",
      "REJECTED",
    ]);
  });
});

describe("MappingReviewDialog 审核弹窗", () => {
  async function openWith(kind: "ACCEPTED" | "REJECTED") {
    const wrapper = mount(MappingReviewDialog, { attachTo: document.body });
    await (
      wrapper.vm as unknown as { openReview: (m: unknown, k: "ACCEPTED" | "REJECTED") => void }
    ).openReview(MAPPING, kind);
    await flushPromises();
    return wrapper;
  }

  async function clickConfirm() {
    const buttons = Array.from(document.body.querySelectorAll("button"));
    const confirm = buttons.find((button) => button.textContent?.includes("确认"));
    await confirm!.click();
    await flushPromises();
    // vee-validate 校验链落在宏任务（setTimeout），flushPromises 不排空
    await new Promise((resolve) => setTimeout(resolve, 50));
  }

  it("采纳提交携带 expectedVersion 且意见可空", async () => {
    const wrapper = await openWith("ACCEPTED");
    await clickConfirm();
    expect(mocks.reviewMapping).toHaveBeenCalledWith(MAPPING.id, {
      decision: "ACCEPTED",
      comment: null,
      expectedVersion: 2,
    });
    wrapper.unmount();
  });

  it("驳回缺意见不提交并提示校验", async () => {
    const wrapper = await openWith("REJECTED");
    await clickConfirm();
    expect(mocks.reviewMapping).not.toHaveBeenCalled();
    expect(bodyText()).toContain("驳回必须填写审核意见");
    wrapper.unmount();
  });

  it("审核提交版本冲突 409 呈错误且弹窗不关闭", async () => {
    // vue-sonner 无 Toaster 挂载不渲染 DOM：错误呈现断言走 toast mock
    const { toast } = await import("vue-sonner");
    mocks.reviewMapping.mockRejectedValue(new Error("版本冲突: 期望 v2，当前 v3"));
    const wrapper = await openWith("ACCEPTED");
    await clickConfirm();
    expect(vi.mocked(toast.error).mock.calls.some((calls) => String(calls[0]).includes("版本冲突"))).toBe(true);
    // 弹窗保持打开（对话框标题仍在 body）
    expect(bodyText()).toContain("采纳映射");
    wrapper.unmount();
  });

  it("驳回填意见后提交携带意见", async () => {
    const wrapper = await openWith("REJECTED");
    const textarea = document.body.querySelector("textarea");
    textarea!.value = "目标属性口径不符";
    textarea!.dispatchEvent(new Event("input", { bubbles: true }));
    await flushPromises();
    await clickConfirm();
    expect(mocks.reviewMapping).toHaveBeenCalledWith(MAPPING.id, {
      decision: "REJECTED",
      comment: "目标属性口径不符",
      expectedVersion: 2,
    });
    wrapper.unmount();
  });
});

describe("MappingDetailDrawer 详情抽屉", () => {
  async function openWith(detail = DETAIL, canWrite = true) {
    mocks.getDetail.mockResolvedValue(detail);
    const wrapper = mount(MappingDetailDrawer, {
      attachTo: document.body,
      props: { canWrite },
    });
    await (wrapper.vm as unknown as { openDetail: (m: unknown) => void }).openDetail(MAPPING);
    await flushPromises();
    return wrapper;
  }

  it("各分区渲染且来源字段已核对", async () => {
    const wrapper = await openWith();
    const text = bodyText();
    expect(text).toContain("基础信息");
    expect(text).toContain("目标属性");
    expect(text).toContain("审核信息");
    expect(text).toContain("修订历史");
    expect(text).toContain("来源字段已核对");
    expect(text).toContain("总金额");
    expect(text).toContain("u1");
    wrapper.unmount();
  });

  it("来源字段缺失时渲染缺失提示", async () => {
    const wrapper = await openWith({
      ...DETAIL,
      sourceFieldCheck: {
        kind: "COLUMN",
        fqn: "pg.shop.orders",
        column: "total",
        sourceFieldMissing: true,
        hint: "元数据中未找到数据表「pg.shop.orders」",
      },
    });
    expect(document.body.querySelector("[data-testid='mapping-source-missing']")!.textContent).toContain(
      "元数据中未找到数据表"
    );
    wrapper.unmount();
  });

  it("修订历史行点击展开快照 JSON", async () => {
    const wrapper = await openWith();
    const rows = Array.from(
      document.body.querySelectorAll("[data-testid='mapping-revision-list'] button")
    );
    await rows[0]!.click();
    await flushPromises();
    expect(bodyText()).toContain('"status": "REVIEW"');
    expect(bodyText()).toContain("口径正确");
    wrapper.unmount();
  });

  it("无写权限隐藏编辑入口", async () => {
    const wrapper = await openWith(DETAIL, false);
    expect(document.body.querySelector("[data-testid='mapping-detail-edit']")).toBeNull();
    wrapper.unmount();
  });
});

describe("SemanticMappingFormDialog 状态默认", () => {
  it("已采纳映射编辑提交按评审中落库（重新过审）", async () => {
    // jsdom 下 reka SelectValue 不渲染已选项（触发器文本恒空），状态默认经提交契约断言
    const wrapper = mount(
      SemanticMappingFormDialog,
      { attachTo: document.body, props: { propertyOptions: [PROPERTY] } }
    );
    await (wrapper.vm as unknown as { openEditDialog: (m: unknown) => void }).openEditDialog({
      ...MAPPING,
      status: "ACCEPTED",
    });
    await flushPromises();
    const buttons = Array.from(document.body.querySelectorAll("button"));
    const save = buttons.find((button) => button.textContent?.includes("保存"));
    await save!.click();
    await flushPromises();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(mocks.updateMapping).toHaveBeenCalledTimes(1);
    const payload = mocks.updateMapping.mock.calls[0]?.[1] as { status?: string };
    expect(payload.status).toBe("REVIEW");
    expect(payload.expectedVersion).toBe(2);
    wrapper.unmount();
  });
});

function rowActionsStub() {
  return defineComponent({
    props: { actions: { default: () => [] } },
    setup: (props) => () =>
      h(
        "div",
        {
          "data-testid": "row-actions",
          "data-keys": JSON.stringify((props.actions as Array<{ key: string }>).map((a) => a.key)),
        },
        ""
      ),
  });
}

function actionKeys(): string[] {
  return JSON.parse(
    document.body.querySelector("[data-testid='row-actions']")?.getAttribute("data-keys") ?? "[]"
  ) as string[];
}

describe("SemanticMappingPanel 行操作裁剪", () => {
  async function mountPanel(canWrite: boolean, status: MappingStatus = "REVIEW") {
    mocks.userHasPermission.mockReturnValue(canWrite);
    mocks.listMappings.mockResolvedValue([{ ...MAPPING, status }]);
    const pinia = createPinia();
    setActivePinia(pinia);
    const wrapper = mount(SemanticMappingPanel, {
      attachTo: document.body,
      global: {
        plugins: [pinia],
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: {
          SemanticMappingFormDialog: true,
          SemanticMappingSuggestDialog: true,
          MappingReviewDialog: true,
          MappingDetailDrawer: true,
          RowActions: rowActionsStub(),
        },
      },
    });
    await flushPromises();
    return wrapper;
  }

  it("可写且评审中：详情/编辑/采纳/驳回/删除五操作齐备", async () => {
    const wrapper = await mountPanel(true);
    expect(actionKeys()).toEqual(["detail", "accept", "reject", "edit", "delete"]);
    wrapper.unmount();
  });

  it("已采纳不显示采纳，已驳回不显示驳回", async () => {
    const accepted = await mountPanel(true, "ACCEPTED");
    expect(actionKeys()).toEqual(["detail", "reject", "edit", "delete"]);
    accepted.unmount();
    const rejected = await mountPanel(true, "REJECTED");
    expect(actionKeys()).toEqual(["detail", "accept", "edit", "delete"]);
    rejected.unmount();
  });

  it("只读：仅查看详情", async () => {
    const wrapper = await mountPanel(false);
    expect(actionKeys()).toEqual(["detail"]);
    wrapper.unmount();
  });
});
