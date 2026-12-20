/**
 * 资产 tab 单元测试（C2 任务 3.3，D4 fallback 路径）
 * 族 list 调用 / 服务 FQN 前缀过滤 / 分页与类型过滤 / 空态
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  listEntities: vi.fn(),
}));

import { listEntities } from "@/ontology/api/shared/entityEngine";
import EntityAssetsTab from "@/ontology/components/detail/EntityAssetsTab.vue";

function mountTab(props: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div />" } }],
  });
  return mount(EntityAssetsTab, {
    props: {
      entityType: "messagingService",
      fqn: "kafka.prod",
      entity: { id: "s1", name: "kafka.prod" },
      ...props,
    },
    global: { plugins: [router] },
  });
}

describe("EntityAssetsTab 资产 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("按服务类型映射资产族并发调 list，FQN 前缀过滤后合并", async () => {
    vi.mocked(listEntities).mockImplementation(async (collection: string) => {
      if (collection === "topics") {
        return [
          { id: "t1", name: "orders", fullyQualifiedName: "kafka.prod.orders" },
          { id: "t2", name: "other", fullyQualifiedName: "kafka.staging.other" },
        ] as never;
      }
      return [];
    });
    const wrapper = mountTab();
    await flushPromises();

    expect(listEntities).toHaveBeenCalledWith("topics");
    const rows = wrapper.findAll('[data-testid^="asset-row-"]');
    expect(rows).toHaveLength(1);
    expect(wrapper.find('[data-testid="asset-row-orders"]').exists()).toBe(true);
    expect(wrapper.text()).not.toContain("kafka.staging.other");
  });

  it("apiService 双族合并且提供类型过滤", async () => {
    vi.mocked(listEntities).mockImplementation(async (collection: string) => {
      if (collection === "apiCollections") {
        return [{ id: "c1", name: "catalog", fullyQualifiedName: "api.svc.catalog" }] as never;
      }
      if (collection === "apiEndpoints") {
        return [
          { id: "e1", name: "getUsers", fullyQualifiedName: "api.svc.catalog.getUsers" },
          { id: "e2", name: "getItems", fullyQualifiedName: "api.svc.catalog.getItems" },
          { id: "e3", name: "e3", fullyQualifiedName: "api.svc.catalog.e3" },
          { id: "e4", name: "e4", fullyQualifiedName: "api.svc.catalog.e4" },
          { id: "e5", name: "e5", fullyQualifiedName: "api.svc.catalog.e5" },
          { id: "e6", name: "e6", fullyQualifiedName: "api.svc.catalog.e6" },
          { id: "e7", name: "e7", fullyQualifiedName: "api.svc.catalog.e7" },
          { id: "e8", name: "e8", fullyQualifiedName: "api.svc.catalog.e8" },
          { id: "e9", name: "e9", fullyQualifiedName: "api.svc.catalog.e9" },
          { id: "e10", name: "e10", fullyQualifiedName: "api.svc.catalog.e10" },
          { id: "e11", name: "e11", fullyQualifiedName: "api.svc.catalog.e11" },
        ] as never;
      }
      return [];
    });
    const wrapper = mountTab({ entityType: "apiService", fqn: "api.svc" });
    await flushPromises();

    expect(listEntities).toHaveBeenCalledWith("apiCollections");
    expect(listEntities).toHaveBeenCalledWith("apiEndpoints");
    // 合并 12 行（1 集合 + 11 端点），默认分页 10 行
    expect(wrapper.findAll('[data-testid^="asset-row-"]')).toHaveLength(10);
    expect(wrapper.text()).toContain("12");
    // 翻页后出现剩余 2 行
    const pageTwo = wrapper.findAll("button").find((button) => button.text() === "2");
    expect(pageTwo).toBeTruthy();
    await pageTwo!.trigger("click");
    expect(wrapper.findAll('[data-testid^="asset-row-"]')).toHaveLength(2);
    // 切到集合族过滤（过滤重置回第 1 页）
    await wrapper.find('[data-testid="assets-filter-apiCollections"]').trigger("click");
    expect(wrapper.findAll('[data-testid^="asset-row-"]')).toHaveLength(1);
    expect(wrapper.find('[data-testid="asset-row-catalog"]').exists()).toBe(true);
  });

  it("无资产时展示空态引导", async () => {
    vi.mocked(listEntities).mockResolvedValue([]);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="assets-empty"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("该服务下暂无资产");
  });

  it("全部族加载失败时展示失败态与重试", async () => {
    vi.mocked(listEntities).mockRejectedValue(new Error("500"));
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="assets-failed"]').exists()).toBe(true);
  });

  it("storageService 映射 containers 族，无命中时空态收尾", async () => {
    vi.mocked(listEntities).mockResolvedValue([]);
    const wrapper = mountTab({ entityType: "storageService", fqn: "s3.main" });
    await flushPromises();

    expect(listEntities).toHaveBeenCalledWith("containers");
    expect(wrapper.find('[data-testid="assets-empty"]').exists()).toBe(true);
  });
});
