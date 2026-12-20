import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { useUserStore } from "@/framework/stores";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";

/**
 * 批1 页面挂载：我的数据仪表盘 + 数据表详情页。
 * 底层 request mock 按 URL 前缀分发（definition 内部直调 request，桶装 mock 无效）。
 */

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

import OmMyDataPage from "@/ontology/pages/om/my-data.vue";

function listBody(data: unknown[] = []) {
  return { data, paging: {} };
}

describe("OmMyDataPage（批1）", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockImplementation(async (url: string) => {
      if (url.startsWith("/api/v1/feed")) return listBody([]);
      if (url.startsWith("/api/v1/kpi")) return listBody([]);
      if (url.startsWith("/api/v1/analytics")) return { data: [] };
      if (url.startsWith("/api/v1/search/query")) {
        return { hits: { total: { value: 0 }, hits: [] }, aggregations: {} };
      }
      return listBody([]);
    });
  });

  it("挂载渲染我的数据仪表盘骨架", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "用户一",
      roles: [],
      permissions: ["ontology:asset:read"],
    });

    const wrapper = mount(OmMyDataPage, {
      global: {
        plugins: [
          pinia,
          createRouter({
            history: createMemoryHistory(),
            routes: [{ path: "/ontology/my-data", component: OmMyDataPage }],
          }),
        ],
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { teleport: true },
      },
    });
    await vi.dynamicImportSettled();
    await flushPromises();

    expect(mocks.request).toHaveBeenCalled();
    expect(wrapper.text().length).toBeGreaterThan(0);
    wrapper.unmount();
  });
});
