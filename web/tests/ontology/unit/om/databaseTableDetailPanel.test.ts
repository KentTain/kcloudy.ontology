/**
 * 数据表详情面板双形态单测：
 * - 嵌入形态：渲染页头行 + 「整页打开」入口；页签切换走本地态（不写路由）
 * - 「整页打开」跳 /ontology/database-table/{fqn}
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { useUserStore } from "@/framework/stores";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

import DatabaseTableDetailPanel from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableDetailPanel.vue";

const TABLE_RESPONSE = {
  id: "t1",
  name: "orders",
  fullyQualifiedName: "pg.shop.public.orders",
  displayName: "订单表",
  description: "",
  entityType: "table",
  columns: [],
  version: 1.0,
};

async function mountPanel(embedded: boolean) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useUserStore().setUserInfo({
    id: "u1",
    username: "u1",
    nickname: "用户一",
    roles: [],
    permissions: ["ontology:table:read", "ontology:table:write"],
  });

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div />" } }],
  });
  await router.push("/ontology/connections");
  await router.isReady();
  const pushSpy = vi.spyOn(router, "push");
  const replaceSpy = vi.spyOn(router, "replace");

  const wrapper = mount(DatabaseTableDetailPanel, {
    props: { fqn: "pg.shop.public.orders", embedded },
    global: {
      plugins: [pinia, router],
      provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
      stubs: { teleport: true },
    },
  });
  await flushPromises();
  return { wrapper, router, pushSpy, replaceSpy };
}

describe("DatabaseTableDetailPanel 嵌入形态", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockImplementation(async (url: string) => {
      if (url.startsWith("/api/v1/tables/name/")) {
        return TABLE_RESPONSE;
      }
      return { data: [], paging: {} };
    });
  });

  it("渲染页头行与「整页打开」入口，点击跳整页路由", async () => {
    const { wrapper, pushSpy } = await mountPanel(true);

    expect(wrapper.text()).toContain("订单表");
    const openButton = wrapper.find('[data-testid="table-open-full-page"]');
    expect(openButton.exists()).toBe(true);
    await openButton.trigger("click");
    expect(pushSpy).toHaveBeenCalledWith("/ontology/database-table/pg.shop.public.orders");
    wrapper.unmount();
  });

  it("页签切换走本地态，不写路由 query", async () => {
    const { wrapper, replaceSpy } = await mountPanel(true);

    const lineageTab = wrapper.findAll("[role=tab]").find((tab) => tab.text().includes("血缘"));
    if (lineageTab) {
      await lineageTab.trigger("mousedown");
      await flushPromises();
    }
    expect(replaceSpy).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});
