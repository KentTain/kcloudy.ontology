/**
 * 连接库页单元测试（左树右内容骨架改造）：
 * ?type= 类型层联动（非法回落 databases）、?node= 树选中协议（非法回落类型节点）、
 * 树 select/create 事件 → router.replace 同步。
 * 树/内容分发/新增弹窗以桩组件替换，验证骨架 wiring。
 */

import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routeQuery: Record<string, string> = {};
const replaceMock = vi.fn();

vi.mock("vue-router", () => ({
  useRoute: () => ({ query: routeQuery, path: "/ontology/connections" }),
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
}));

vi.mock("@/ontology/components/om/connections/ConnectionTree.vue", () => ({
  default: {
    name: "ConnectionTree",
    props: ["modelValue", "createPermission", "typeTab"],
    emits: ["select", "create", "update:modelValue"],
    template: `<div data-testid="connection-tree">
      <button data-testid="tree-select-type" @click="$emit('select', { kind: 'type', name: 'APIs', typeTab: 'api', expandable: true })"></button>
      <button data-testid="tree-select-service" @click="$emit('select', { kind: 'service', fqn: 'hr-pg', name: 'hr-pg', typeTab: 'databases', expandable: true })"></button>
      <button data-testid="tree-select-table" @click="$emit('select', { kind: 'table', fqn: 'pg.shop.public.orders', name: 'orders', typeTab: 'databases', expandable: false })"></button>
      <button data-testid="tree-create" @click="$emit('create', 'databases')"></button>
    </div>`,
  },
}));

vi.mock("@/ontology/components/om/connections/ConnectionContentSwitch.vue", () => ({
  default: {
    name: "ConnectionContentSwitch",
    props: ["node", "fallbackTab"],
    template: `<div data-testid="content-switch">{{ node ? node.kind + ":" + (node.fqn || node.tab || "-") : "none" }}|{{ fallbackTab }}</div>`,
  },
}));

vi.mock("@/ontology/components/om/settings/services/AddServiceDialog.vue", () => ({
  default: {
    name: "AddServiceDialog",
    props: ["open", "currentServiceCategory"],
    template: `<div data-testid="add-service-dialog" v-if="open">{{ currentServiceCategory }}</div>`,
  },
}));

import ConnectionsPage from "@/ontology/pages/om/connections/index.vue";

function mountPage() {
  return mount(ConnectionsPage, {
    global: {
      plugins: [createPinia()],
      stubs: { teleport: true },
    },
  });
}

beforeEach(() => {
  setActivePinia(createPinia());
  for (const key of Object.keys(routeQuery)) delete routeQuery[key];
  replaceMock.mockClear();
});

describe("连接库页（左树右内容骨架）", () => {
  it("无 ?node= 默认选中类型节点 databases 并传给右内容区", () => {
    const wrapper = mountPage();
    expect(wrapper.find('[data-testid="content-switch"]').text()).toBe("type:databases|databases");
  });

  it("非法 ?type= 回落 databases（沿旧语义）", () => {
    routeQuery.type = "not-a-type";
    const wrapper = mountPage();
    expect(wrapper.find('[data-testid="content-switch"]').text()).toBe("type:databases|databases");
  });

  it("非法 ?node= 回落类型节点", () => {
    routeQuery.node = "unknownKind::x";
    const wrapper = mountPage();
    expect(wrapper.find('[data-testid="content-switch"]').text()).toBe("type:databases|databases");
  });

  it("?node=service:: 还原服务节点（右内容区收到 service + fqn）", () => {
    routeQuery.node = "service::hr-pg";
    routeQuery.type = "databases";
    const wrapper = mountPage();
    expect(wrapper.find('[data-testid="content-switch"]').text()).toBe("service:hr-pg|databases");
  });

  it("?node=table:: 还原表节点", () => {
    routeQuery.node = "table::pg.shop.public.orders";
    routeQuery.type = "databases";
    const wrapper = mountPage();
    expect(wrapper.find('[data-testid="content-switch"]').text()).toBe(
      "table:pg.shop.public.orders|databases"
    );
  });

  it("树选中类型节点 → router.replace 同步 ?type= 与 ?node=", async () => {
    const wrapper = mountPage();
    await wrapper.find('[data-testid="tree-select-type"]').trigger("click");
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(replaceMock.mock.calls[0][0].query).toMatchObject({ type: "api", node: "type::api" });
  });

  it("树选中服务节点 → 同步 node=service:: 并回落类型 databases，清除 ?tab=", async () => {
    routeQuery.tab = "pipelines";
    const wrapper = mountPage();
    await wrapper.find('[data-testid="tree-select-service"]').trigger("click");
    expect(replaceMock).toHaveBeenCalledTimes(1);
    expect(replaceMock.mock.calls[0][0].query).toMatchObject({
      type: "databases",
      node: "service::hr-pg",
    });
    expect(replaceMock.mock.calls[0][0].query.tab).toBeUndefined();
  });

  it("树选中表节点 → 同步 node=table::", async () => {
    const wrapper = mountPage();
    await wrapper.find('[data-testid="tree-select-table"]').trigger("click");
    expect(replaceMock.mock.calls[0][0].query).toMatchObject({
      type: "databases",
      node: "table::pg.shop.public.orders",
    });
  });

  it("树 create 事件打开新增弹窗并预填服务类别", async () => {
    const wrapper = mountPage();
    expect(wrapper.find('[data-testid="add-service-dialog"]').exists()).toBe(false);
    await wrapper.find('[data-testid="tree-create"]').trigger("click");
    expect(wrapper.find('[data-testid="add-service-dialog"]').text()).toBe("databaseServices");
  });
});
