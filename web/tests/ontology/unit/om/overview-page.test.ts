import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import OmOverviewPage from "@/ontology/pages/om/overview.vue";

/**
 * T9 总览组装页挂载：统计卡（my-data 迁入）+ 资产/应用分析视图（洞察迁入）骨架。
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

function emptyBody() {
  return { data: [], paging: {}, results: [] };
}

describe("OmOverviewPage（T9）", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    mocks.request.mockReset();
    mocks.request.mockImplementation(async () => emptyBody());
  });

  it("挂载渲染总览骨架：统计卡 + 资产分析 + 应用分析", async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/ontology/overview", component: OmOverviewPage }],
    });
    const pushSpy = vi.spyOn(router, "push").mockResolvedValue(undefined);
    const wrapper = mount(OmOverviewPage, {
      global: {
        plugins: [router],
        stubs: { teleport: true },
      },
    });
    await vi.dynamicImportSettled();
    await flushPromises();
    await flushPromises();

    expect(wrapper.find('[data-testid="overview-stats"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="overview-data-assets"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="overview-app-analytics"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("总览");
    expect(wrapper.text()).toContain("资产分析");
    expect(wrapper.text()).toContain("应用分析");
    // 统计卡：my-data 两 widget 迁入
    expect(wrapper.text()).toContain("所有数据资产");
    expect(wrapper.text()).toContain("治理目标");
    // KPI 概览卡跳业务指标·治理目标 Tab（事件绑定不落 html，emit 后断言 push）
    const kpiHeader = wrapper
      .findAllComponents({ name: "MyDataWidgetHeader" })
      .find((header) => String(header.props("title")).includes("治理目标"));
    expect(kpiHeader).toBeTruthy();
    kpiHeader!.vm.$emit("title-click");
    expect(pushSpy).toHaveBeenCalledWith("/ontology/governance/metrics?tab=kpis");
    expect(mocks.request).toHaveBeenCalled();
    wrapper.unmount();
  }, 30_000);
});
