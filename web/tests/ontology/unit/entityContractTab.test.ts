/**
 * Contract tab 单元测试（C8 任务 4.5）
 * 四场景：面板展示（四区块+双徽标）/ 空态兜底 / 创建提交 / 加载失败局部错误不外溢
 * 另含权限守卫（tab 级 contract permission 过滤，在 entityTabRegistry 断言启用集）
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/quality/contract", () => ({
  listContractsByEntity: vi.fn(),
  getProductContract: vi.fn(),
  createContract: vi.fn(),
  getContractResults: vi.fn(),
}));
vi.mock("@/ontology/api/quality/quality", () => ({
  listTestSuites: vi.fn(async () => []),
}));

import {
  createContract,
  getProductContract,
  listContractsByEntity,
} from "@/ontology/api/quality/contract";
import { listTestSuites } from "@/ontology/api/quality/quality";
import EntityContractTab from "@/ontology/components/detail/EntityContractTab.vue";

const CONTRACT = {
  id: "dc1",
  name: "orders-contract",
  fullyQualifiedName: "pg.crm.public.orders.orders-contract",
  entityStatus: "Active",
  entity: { type: "table", fullyQualifiedName: "pg.crm.public.orders" },
  schema: [{ name: "order_id" }, { name: "amount" }],
  semantics: [{ description: "订单金额为含税口径" }],
  sla: { freshness: 24 },
  qualityExpectations: [{ expectation: "row_count > 0" }],
  latestResult: { status: "Failed", timestamp: 1727600000000, message: "1/2 checks failed" },
  testSuite: { fullyQualifiedName: "pg.crm.public.orders.testSuite" },
};

function mountTab(props?: Record<string, unknown>) {
  return mount(EntityContractTab, {
    props: {
      entityType: "table",
      fqn: "pg.crm.public.orders",
      entity: { id: "e1", name: "orders", fullyQualifiedName: "pg.crm.public.orders" },
      ...props,
    },
  });
}

describe("EntityContractTab 契约 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("面板展示：四区块 + entityStatus/latestResult 徽标", async () => {
    vi.mocked(listContractsByEntity).mockResolvedValue([CONTRACT] as never);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="contract-panel"]').exists()).toBe(true);
    const status = wrapper.find('[data-testid="contract-status"]');
    expect(status.exists()).toBe(true);
    expect(status.text()).toContain("Active");
    const latest = wrapper.find('[data-testid="contract-latest-result"]');
    expect(latest.exists()).toBe(true);
    expect(latest.text()).toContain("Failed");
    expect(wrapper.find('[data-testid="contract-schema"]').text()).toContain("order_id");
    expect(wrapper.find('[data-testid="contract-semantics"]').text()).toContain("含税口径");
    expect(wrapper.find('[data-testid="contract-sla"]').text()).toContain("24");
    expect(wrapper.find('[data-testid="contract-quality"]').text()).toContain("row_count > 0");
    expect(listContractsByEntity).toHaveBeenCalledWith("pg.crm.public.orders");
  });

  it("dataProduct 形态走挂接端点，404 归空态", async () => {
    vi.mocked(getProductContract).mockRejectedValue(new Error("404") as never);
    const wrapper = mountTab({ entityType: "dataProduct", entity: { id: "dp-1" } });
    await flushPromises();
    expect(getProductContract).toHaveBeenCalledWith("dp-1");
    expect(wrapper.find('[data-testid="contract-empty"]').exists()).toBe(true);
  });

  it("空态兜底：无契约展示创建入口，页面无致命错误", async () => {
    vi.mocked(listContractsByEntity).mockResolvedValue([] as never);
    const wrapper = mountTab();
    await flushPromises();

    const empty = wrapper.find('[data-testid="contract-empty"]');
    expect(empty.exists()).toBe(true);
    expect(wrapper.find('[data-testid="create-contract"]').exists()).toBe(true);
  });

  it("创建提交：最小表单组装 entity 引用与可选 sla/testSuite", async () => {
    vi.mocked(listContractsByEntity).mockResolvedValue([] as never);
    vi.mocked(listTestSuites).mockResolvedValue([
      { id: "s1", name: "orders-suite", fullyQualifiedName: "pg.crm.public.orders.testSuite" },
    ] as never);
    vi.mocked(createContract).mockResolvedValue(CONTRACT as never);
    const wrapper = mountTab();
    await flushPromises();

    await wrapper.find('[data-testid="create-contract"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-testid="contract-form"]').exists()).toBe(true);

    const nameInput = wrapper.find('[data-testid="contract-name-input"] input');
    await nameInput.setValue("orders-contract");
    // 选择既有套件（Select 组件桩化后直接操作原生 select）
    const suiteSelect = wrapper.find('[data-testid="contract-suite-select"] select');
    if (suiteSelect.exists()) {
      await suiteSelect.setValue("s1");
    }
    const freshnessInput = wrapper.find('[data-testid="contract-freshness-input"] input');
    if (freshnessInput.exists()) {
      await freshnessInput.setValue("24");
    }
    await wrapper.find('[data-testid="submit-contract"]').trigger("click");
    await flushPromises();

    expect(createContract).toHaveBeenCalled();
    const body = vi.mocked(createContract).mock.calls[0][0] as Record<string, unknown>;
    expect(body.name).toBe("orders-contract");
    expect(body.entity).toEqual({ type: "table", fullyQualifiedName: "pg.crm.public.orders" });
    // 套件与 freshness 可选字段：填了就进 body
    expect(body.testSuite).toEqual({ id: "s1", type: "testSuite" });
    expect(body.sla).toEqual({ freshness: 24 });
  });

  it("加载失败：局部错误态不外溢（不抛未捕获异常）", async () => {
    vi.mocked(listContractsByEntity).mockRejectedValue(new Error("500") as never);
    const wrapper = mountTab();
    await flushPromises();
    expect(wrapper.find('[data-testid="contract-error"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="contract-panel"]').exists()).toBe(false);
  });
});
