import { flushPromises, mount } from "@vue/test-utils";
import { createPinia } from "pinia";
import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";

/**
 * 阶段 4 垂直切片：Alon 版资产探索页挂载链路。
 * mock 底层 metadataRequest（definition 内部直调 request，mock 桶装导出无效——
 * 与移植 definition 测试同套路），按 URL 分发树聚合/列表响应，验证
 * 页面→useExploreData→ExploreTree→AssetManager 全链可渲染。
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

import OmExplorePage from "@/ontology/pages/om/explore.vue";

function esResponse(hits: unknown[] = [], entityTypeCount = 0) {
  return {
    hits: {
      total: { value: hits.length },
      hits: hits.map((h, i) => ({ _id: `id-${i}`, _source: h })),
    },
    aggregations: {
      entityType: {
        buckets: entityTypeCount ? [{ key: "table", doc_count: entityTypeCount }] : [],
      },
    },
  };
}

describe("OmExplorePage（阶段 4 垂直切片）", () => {
  it("挂载后加载树聚合与资产列表，渲染树根分组", async () => {
    mocks.request.mockImplementation(async (url: string) => {
      if (url.startsWith("/api/v1/search/query")) {
        return esResponse([], 3);
      }
      return esResponse();
    });

    const wrapper = mount(OmExplorePage, {
      global: {
        plugins: [
          createPinia(),
          createRouter({
            history: createMemoryHistory(),
            routes: [{ path: "/ontology/explore", component: OmExplorePage }],
          }),
        ],
        // 模块壳（OntologyModuleLayout）在真实应用 provide MessageBox；直挂页面测试补桩
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { teleport: true },
      },
    });
    await vi.dynamicImportSettled();
    await flushPromises();

    expect(wrapper.text()).toContain("资产列表");
    // 树根按聚合 buckets 组装（数据库根组聚合 table 计数 > 0 时可见）
    expect(mocks.request).toHaveBeenCalled();
    expect(wrapper.text()).toContain("数据库");
    wrapper.unmount();
  });
});
