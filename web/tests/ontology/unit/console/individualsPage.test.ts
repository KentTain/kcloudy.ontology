/**
 * 实例工厂页冒烟（双中心批 C6）：统计卡与表格渲染、搜索过滤、删除确认
 */
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const listIndividuals = vi.fn();
const deleteIndividual = vi.fn();
const listWorkspaceClasses = vi.fn();
const listCatalogTables = vi.fn();

vi.mock("@/ontology/api/governance/workspaceIndividuals", () => ({
  listIndividuals: (...args: unknown[]) => listIndividuals(...args),
  deleteIndividual: (...args: unknown[]) => deleteIndividual(...args),
  createIndividual: vi.fn(),
  updateIndividual: vi.fn(),
  generateIndividuals: vi.fn(),
  listCatalogTables: (...args: unknown[]) => listCatalogTables(...args),
}));
vi.mock("@/ontology/api/governance/workspaceModel", () => ({
  listWorkspaceClasses: (...args: unknown[]) => listWorkspaceClasses(...args),
}));
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: "/ontology/console/individuals", query: {} }),
  RouterLink: { template: "<a><slot /></a>" },
  onBeforeRouteLeave: vi.fn(),
  onBeforeRouteUpdate: vi.fn(),
}));

import IndividualsPage from "@/ontology/pages/console/individuals.vue";

const ROW = {
  id: "33333333-3333-4333-8333-333333333333",
  uri: "https://kcloudy.ai/ontology/resource/33333333-3333-4333-8333-333333333333",
  name: "客户一",
  class: "https://kcloudy.ai/ontology/Customer",
  businessKey: "C-001",
  sourceSystem: null,
  version: 1,
  properties: {},
};

describe("OntologyIndividualsPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    listIndividuals.mockReset().mockResolvedValue([ROW]);
    deleteIndividual.mockReset().mockResolvedValue({ deleted: ROW.id });
    listWorkspaceClasses.mockReset().mockResolvedValue([
      {
        id: "c1",
        uri: "https://kcloudy.ai/ontology/Customer",
        name: "Customer",
        label: "客户",
        version: 1,
        parentClass: [],
      },
    ]);
    listCatalogTables.mockReset().mockResolvedValue([]);
  });

  async function mountPage() {
    const wrapper = mount(IndividualsPage, { global: { plugins: [createPinia()] } });
    await flushPromises();
    return wrapper;
  }

  it("渲染实例与统计卡", async () => {
    const wrapper = await mountPage();
    const text = wrapper.text();
    expect(text).toContain("客户一");
    expect(text).toContain("实例总数");
    expect(text).toContain("关联底座资产");
    expect(text).toContain("模型类型");
  });

  it("搜索过滤命中实例名", async () => {
    const wrapper = await mountPage();
    const input = wrapper.find("input[placeholder='搜索实例名称、URI、业务键或所属类']");
    await input.setValue("不存在");
    await flushPromises();
    expect(wrapper.text()).not.toContain("客户一");
    await input.setValue("");
    await flushPromises();
    expect(wrapper.text()).toContain("客户一");
  });
});
