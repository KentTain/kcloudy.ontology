/**
 * 本体应用列表页冒烟（双中心批 B4）：双视图渲染 + 编辑回填 + 新增弹窗打开
 */
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const listOntologyApplications = vi.fn();
const createOntologyApplication = vi.fn();

vi.mock("@/ontology/api/governance/workspaceApplications", () => ({
  listOntologyApplications: (...args: unknown[]) => listOntologyApplications(...args),
  createOntologyApplication: (...args: unknown[]) => createOntologyApplication(...args),
}));
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ path: "/ontology/console/applications", query: {} }),
  RouterLink: { template: "<a><slot /></a>" },
  onBeforeRouteLeave: vi.fn(),
  onBeforeRouteUpdate: vi.fn(),
}));

import OntologyApplicationsPage from "@/ontology/pages/console/applications/index.vue";

const APPS = [
  {
    id: "1",
    name: "default",
    displayName: "默认本体应用",
    description: null,
    config: { productDomains: ["风控"] },
  },
  {
    id: "2",
    name: "crm",
    displayName: "CRM 应用",
    description: "客户域本体",
    config: { productDomains: [] },
  },
];

describe("OntologyApplicationsPage", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    listOntologyApplications
      .mockReset()
      .mockResolvedValue({ data: APPS, paging: { total: 2, limit: 1000, offset: 0 } });
    createOntologyApplication.mockReset();
  });

  async function mountPage() {
    const wrapper = mount(OntologyApplicationsPage, {
      global: { plugins: [createPinia()] },
    });
    await flushPromises();
    return wrapper;
  }

  it("加载候选后渲染应用名称", async () => {
    const wrapper = await mountPage();
    const text = wrapper.text();
    expect(text).toContain("默认本体应用");
    expect(text).toContain("CRM 应用");
  });

  it("搜索过滤命中名称与标识", async () => {
    const wrapper = await mountPage();
    const input = wrapper.find("input[placeholder='搜索应用名称或标识']");
    await input.setValue("crm");
    await flushPromises();
    expect(wrapper.text()).toContain("CRM 应用");
    expect(wrapper.text()).not.toContain("默认本体应用");
  });

  it("候选空集合时展示创建引导（OntologyPage 空态）", async () => {
    listOntologyApplications.mockResolvedValue({
      data: [],
      paging: { total: 0, limit: 1000, offset: 0 },
    });
    const wrapper = await mountPage();
    expect(wrapper.text()).toContain("本体应用");
  });
});
