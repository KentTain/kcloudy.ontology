/**
 * EntitySuiteCasesTab 套件用例 tab 单元测试（C8 任务 5.2）
 * basic 形态按 entityLink 聚合只读 + logical 形态挂载列表/挂载弹窗/摘除 confirm
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/quality/quality", () => ({
  listTestCases: vi.fn(async () => []),
  mountLogicalTestCases: vi.fn(async () => []),
  removeLogicalTestCase: vi.fn(async () => ({})),
  getLatestTestCaseResult: vi.fn(async () => ({ result: null })),
}));
vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn(
    (error: { response?: { data?: { detail?: string } } }, fallback: string) =>
      error?.response?.data?.detail ?? fallback
  ),
}));

import {
  getLatestTestCaseResult,
  listTestCases,
  mountLogicalTestCases,
  removeLogicalTestCase,
} from "@/ontology/api/quality/quality";
import EntitySuiteCasesTab from "@/ontology/components/detail/EntitySuiteCasesTab.vue";

const BASIC_ENTITY = {
  id: "s1",
  fullyQualifiedName: "pg.crm.public.orders.testSuite",
  basicEntityReference: "pg.crm.public.orders",
};
const LOGICAL_ENTITY = { id: "s2", fullyQualifiedName: "logical-suite" };

const CASES = [
  {
    id: "c1",
    name: "not_null_id",
    fullyQualifiedName: "pg.crm.public.orders.testSuite.not_null_id",
    entityLink: "<#E::table::pg.crm.public.orders>",
    testSuite: { fullyQualifiedName: "pg.crm.public.orders.testSuite" },
  },
  {
    id: "c2",
    name: "row_count",
    fullyQualifiedName: "logical-suite.row_count",
    testSuite: { fullyQualifiedName: "logical-suite" },
  },
  {
    id: "c3",
    name: "freshness",
    fullyQualifiedName: "other-suite.freshness",
    testSuite: { fullyQualifiedName: "other-suite" },
  },
];

function mountTab(entity: Record<string, unknown>) {
  return mount(EntitySuiteCasesTab, {
    props: { entityType: "testSuite", fqn: String(entity.fullyQualifiedName), entity },
  });
}

describe("EntitySuiteCasesTab 套件用例 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listTestCases).mockResolvedValue(CASES as never);
  });

  it("basic 形态：按 entityLink 聚合只读 + 归属实体提示 + 最新结果", async () => {
    const wrapper = mountTab(BASIC_ENTITY);
    await flushPromises();

    expect(wrapper.find('[data-testid="suite-form-badge"]').text()).toContain("basic");
    expect(wrapper.find('[data-testid="basic-readonly-hint"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="basic-readonly-hint"]').text()).toContain(
      "pg.crm.public.orders"
    );
    expect(
      wrapper
        .find('[data-testid="suite-case-row-pg.crm.public.orders.testSuite.not_null_id"]')
        .exists()
    ).toBe(true);
    expect(wrapper.find('[data-testid="suite-case-row-logical-suite.row_count"]').exists()).toBe(
      false
    );
    expect(wrapper.find('[data-testid="mount-cases-button"]').exists()).toBe(false);
    expect(getLatestTestCaseResult).toHaveBeenCalledWith(
      "pg.crm.public.orders.testSuite.not_null_id"
    );
  });

  it("logical 形态：挂载列表 + 摘除 confirm 接线 DELETE", async () => {
    const wrapper = mountTab(LOGICAL_ENTITY);
    await flushPromises();

    expect(wrapper.find('[data-testid="suite-form-badge"]').text()).toContain("logical");
    expect(wrapper.find('[data-testid="basic-readonly-hint"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="suite-case-row-logical-suite.row_count"]').exists()).toBe(
      true
    );
    expect(wrapper.find('[data-testid="suite-case-row-other-suite.freshness"]').exists()).toBe(
      false
    );

    await wrapper.find('[data-testid="unmount-logical-suite.row_count"]').trigger("click");
    await flushPromises();
    expect(removeLogicalTestCase).toHaveBeenCalledWith("s2", "c2");
    // 摘除后刷新重新聚合
    expect(listTestCases).toHaveBeenCalledTimes(2);
  });

  it("挂载弹窗：列未挂载用例，勾选提交走 bulk PUT", async () => {
    const wrapper = mountTab(LOGICAL_ENTITY);
    await flushPromises();

    await wrapper.find('[data-testid="mount-cases-button"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-testid="mount-form"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="mount-case-c1"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="mount-case-c3"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="mount-case-c2"]').exists()).toBe(false);

    const checkbox = wrapper.find('[data-testid="mount-case-c1"] input');
    await checkbox.setValue(true);
    await wrapper.find('[data-testid="confirm-mount"]').trigger("click");
    await flushPromises();
    expect(mountLogicalTestCases).toHaveBeenCalledWith("s2", ["c1"]);
  });
});
