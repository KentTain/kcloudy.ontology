/**
 * 本体应用详情布局冒烟（应用详情布局改造批 A1）：
 * 路由 :name 同步 store、无效应用名回列表、侧栏权限过滤、虚拟默认应用豁免校验
 */
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, expect, it, vi } from "vitest";

const listOntologyApplications = vi.fn();

vi.mock("@/ontology/api/governance/workspaceApplications", () => ({
  listOntologyApplications: (...args: unknown[]) => listOntologyApplications(...args),
}));

const replace = vi.fn();
let routeParams: Record<string, string> = { name: "crm" };
vi.mock("vue-router", () => ({
  useRouter: () => ({ push: vi.fn(), replace }),
  useRoute: () => ({
    params: routeParams,
    path: `/ontology/console/applications/${routeParams.name}/modeling`,
  }),
  RouterLink: { template: "<a><slot /></a>" },
  RouterView: { template: "<div><slot /></div>" },
}));

const granted = new Set<string>();
vi.mock("@/framework/stores", () => ({
  useUserStore: () => ({ hasPermission: (code: string) => granted.has(code) }),
}));

import ApplicationDetailLayout from "@/ontology/pages/console/applications/[name]/ApplicationDetailLayout.vue";
import { useOntologyApplicationStore } from "@/ontology/stores/ontology-application";

const APPS = [
  { id: "1", name: "default", displayName: "默认本体应用", description: null, config: {} },
  { id: "2", name: "crm", displayName: "CRM 应用", description: null, config: {} },
];

beforeEach(() => {
  setActivePinia(createPinia());
  granted.clear();
  granted.add("ontology:model:read");
  listOntologyApplications.mockReset().mockResolvedValue({ data: APPS });
  replace.mockClear();
  routeParams = { name: "crm" };
});

async function mountLayout() {
  const wrapper = mount(ApplicationDetailLayout);
  await flushPromises();
  return wrapper;
}

it("路由 :name 先于子视图同步进 store", async () => {
  const store = useOntologyApplicationStore();
  await mountLayout();
  expect(store.currentName).toBe("crm");
});

it("含 % 的应用名不再二次解码抛 URIError（审查修复①）", async () => {
  routeParams = { name: "app%x" };
  await mountLayout();
  // 名字未在候选中（无效名）→ 走既有的回列表路径；关键断言：同步过程未抛 URIError
  expect(replace).toHaveBeenCalledWith("/ontology/console/applications");
});

it("无效应用名回应用列表页", async () => {
  routeParams = { name: "ghost" };
  await mountLayout();
  expect(replace).toHaveBeenCalledWith("/ontology/console/applications");
});

it("虚拟默认应用豁免存在性校验", async () => {
  routeParams = { name: "default" };
  await mountLayout();
  expect(replace).not.toHaveBeenCalled();
});

it("无权限菜单项被过滤、有权项保留", async () => {
  granted.add("ontology:skos:read");
  granted.delete("ontology:model:read");
  const wrapper = await mountLayout();
  expect(wrapper.text()).not.toContain("可视化建模");
  expect(wrapper.text()).toContain("SKOS 概念");
});

it("当前路由子项高亮", async () => {
  const wrapper = await mountLayout();
  const active = wrapper
    .findAll("a")
    .find((a) => a.classes().some((c) => c.includes("text-primary")));
  expect(active?.text()).toContain("可视化建模");
});
