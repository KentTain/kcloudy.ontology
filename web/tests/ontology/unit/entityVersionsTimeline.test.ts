/**
 * 版本时间线单元测试（C2 任务 4.3）
 * 倒序版本号 / 快照时间 / 一键 diff 链接 / 单版本对比禁用 / 空态
 */

import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import EntityVersionsTimeline from "@/ontology/components/detail/EntityVersionsTimeline.vue";

function mountTimeline(versions: unknown[], entityType = "table", fqn = "pg.crm.public.orders") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div />" } }],
  });
  return mount(EntityVersionsTimeline, {
    props: { versions: versions as never, entityType, fqn },
    global: { plugins: [router] },
  });
}

describe("EntityVersionsTimeline 版本时间线", () => {
  it("倒序渲染版本号与快照时间，diff 链接指向版本对比路由", async () => {
    const wrapper = mountTimeline([
      { version: 1, updatedAt: "2026-09-20T10:00:00Z" },
      { version: 3, updatedAt: "2026-09-26T10:00:00Z" },
      { version: 2, updatedAt: "2026-09-24T10:00:00Z" },
    ]);
    await flushPromises();

    const rows = wrapper.findAll('[data-testid^="version-row-"]');
    expect(rows).toHaveLength(3);
    expect(rows[0].attributes("data-testid")).toBe("version-row-3");
    expect(rows[2].attributes("data-testid")).toBe("version-row-1");

    // data-testid 被 Button attrs 透传吸到内层 button，外层 <a> 从行内取
    const link = wrapper.find('[data-testid="version-row-3"] a');
    expect(link.attributes("href")).toBe(
      "/ontology/entities/table/pg.crm.public.orders/versions/3"
    );
    // 日期渲染随宿主 locale（zh-CN 为 2026/9/26，en 为 9/26/2026），
    // 断言取两格式公共片段，避免环境敏感失败
    const rowText = wrapper.find('[data-testid="version-row-3"]').text();
    expect(rowText).toContain("9/26");
    expect(rowText).toContain("2026");
  });

  it("单版本时对比按钮禁用并提示无对比对象", async () => {
    const wrapper = mountTimeline([{ version: 1, updatedAt: "2026-09-20T10:00:00Z" }]);
    await flushPromises();

    const button = wrapper.find('[data-testid="version-diff-1"]');
    expect(button.attributes("disabled")).toBeDefined();
    expect(wrapper.find('a[data-testid="version-diff-1"]').exists()).toBe(false);
    expect(wrapper.text()).toContain("仅一个版本，暂无对比对象");
  });

  it("无版本快照时展示空态", () => {
    const wrapper = mountTimeline([]);
    expect(wrapper.find('[data-testid="versions-empty"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("暂无版本快照");
  });
});
