/**
 * 版本对比页单元测试（P2 任务 6.4）
 * 三色标注（增/删/改）+ 差异值渲染 / 未变更折叠 / 版本不存在空态
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  getEntityByName: vi.fn(),
  listEntityVersions: vi.fn(),
  getEntityVersion: vi.fn(),
}));

import { getEntityByName, listEntityVersions } from "@/ontology/api/shared/entityEngine";
import EntityVersionDiffPage from "@/ontology/pages/entity/EntityVersionDiffPage.vue";

/** v1 与 v2 构造 增(tags)/删(deprecated)/改(description/version) 四类差异 */
const v1 = {
  entityId: "e1",
  name: "orders_topic",
  fullyQualifiedName: "kafka.prod.orders",
  version: 1,
  description: "旧描述",
  deprecated: true,
  owner: { id: "u1", name: "张三" },
};

const v2 = {
  entityId: "e1",
  name: "orders_topic",
  fullyQualifiedName: "kafka.prod.orders",
  version: 2,
  description: "新描述",
  tags: ["PII.Sensitive"],
  owner: { id: "u1", name: "张三" },
};

function mountDiff(version: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: "/ontology/entities/:entityType/:fqn/versions/:version",
        component: EntityVersionDiffPage,
      },
    ],
  });
  router.push(`/ontology/entities/topic/kafka.prod.orders/versions/${version}`);
  // baseVersion 在 setup 时一次性读取 route.params，必须等初始导航完成再挂载
  return router
    .isReady()
    .then(() => mount(EntityVersionDiffPage, { global: { plugins: [router] } }));
}

describe("EntityVersionDiffPage 版本对比页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getEntityByName).mockResolvedValue({
      id: "e1",
      name: "orders_topic",
      fullyQualifiedName: "kafka.prod.orders",
    } as never);
    vi.mocked(listEntityVersions).mockResolvedValue([v1, v2]);
  });

  it("按路由版本号取 base，默认对比上一版本", async () => {
    const wrapper = await mountDiff("2");
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="version-selectors"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("v1");
    expect(wrapper.text()).toContain("v2");
  });

  it("三色标注：新增/删除/修改徽章与前后值渲染", async () => {
    const wrapper = await mountDiff("2");
    await flushPromises();
    await flushPromises();
    const payload = wrapper.find('[data-testid="diff-payload"]').text();
    expect(payload).toContain("新增");
    expect(payload).toContain("删除");
    expect(payload).toContain("修改");
    expect(payload).toContain("tags");
    expect(payload).toContain("PII.Sensitive");
    expect(payload).toContain("deprecated");
    expect(payload).toContain("旧描述");
    expect(payload).toContain("新描述");
  });

  it("核心列差异独立渲染（version 1 → 2）", async () => {
    const wrapper = await mountDiff("2");
    await flushPromises();
    await flushPromises();
    const core = wrapper.find('[data-testid="diff-core"]').text();
    expect(core).toContain("version");
    expect(core).toContain("修改");
  });

  it("未变更字段折叠展示", async () => {
    const wrapper = await mountDiff("2");
    await flushPromises();
    await flushPromises();
    expect(wrapper.text()).toContain("未变更字段（1）");
    expect(wrapper.text()).toContain("owner");
  });

  it("版本不存在时空态并回退版本列表", async () => {
    const wrapper = await mountDiff("9.9");
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="diff-missing"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="diff-payload"]').exists()).toBe(false);
    expect(wrapper.text()).toContain("回退版本列表");
  });
});
