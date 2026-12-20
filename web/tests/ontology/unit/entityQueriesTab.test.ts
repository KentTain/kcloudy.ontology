/**
 * 查询 tab 单元测试（C2 5.4/5.5）：AddQuery name/SQL 提交（D12——SQL 必填、
 * name 可缺省）→ 创建成功刷新列表并跳 QueryView；空 SQL 提交被阻断。
 */
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import EntityQueriesTab from "@/ontology/components/detail/EntityQueriesTab.vue";

const listQueries = vi.fn();
const createQuery = vi.fn();
const addQueryUsage = vi.fn();
const removeQueryUsage = vi.fn();

vi.mock("@/ontology/api/shared/entityDataPlane", () => ({
  listQueries: (...args: unknown[]) => listQueries(...args),
  createQuery: (...args: unknown[]) => createQuery(...args),
  addQueryUsage: (...args: unknown[]) => addQueryUsage(...args),
  removeQueryUsage: (...args: unknown[]) => removeQueryUsage(...args),
}));

vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: (error: unknown, fallback: string) =>
    (error as { response?: { data?: { message?: string } } })?.response?.data?.message ?? fallback,
}));

function buildRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/ontology/queries/:fqn/view", component: { template: "<div />" } },
      { path: "/:pathMatch(.*)*", component: { template: "<div />" } },
    ],
  });
}

const ENTITY = {
  id: "e1",
  name: "orders",
  fullyQualifiedName: "pg.public.orders",
};

async function mountTab() {
  const router = buildRouter();
  const pushSpy = vi.spyOn(router, "push").mockResolvedValue(undefined);
  const wrapper = mount(EntityQueriesTab, {
    props: { collection: "tables", entityType: "table", entity: ENTITY as never },
    global: { plugins: [router] },
  });
  await flushPromises();
  return { wrapper, pushSpy };
}

describe("EntityQueriesTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    listQueries.mockResolvedValue([
      {
        id: "q1",
        name: "top_users",
        fullyQualifiedName: "svc.db.top_users",
        query: "SELECT user_id FROM orders",
      },
    ]);
  });

  it("AddQuery 提交创建后刷新列表并跳 QueryView", async () => {
    createQuery.mockResolvedValue({
      id: "q9",
      name: "top_users",
      fullyQualifiedName: "svc.db.top_users",
      query: "SELECT 1",
    });
    const { wrapper, pushSpy } = await mountTab();

    await wrapper.find('[data-testid="create-query-button"]').trigger("click");
    expect(wrapper.find('[data-testid="create-query-form"]').exists()).toBe(true);

    await wrapper.find('[data-testid="create-query-name"] input').setValue("top_users");
    await wrapper.find('[data-testid="create-query-sql"]').setValue("SELECT 1");
    await wrapper.find('[data-testid="create-query-submit"]').trigger("click");
    await flushPromises();

    expect(createQuery).toHaveBeenCalledTimes(1);
    expect(createQuery).toHaveBeenCalledWith({ name: "top_users", query: "SELECT 1" });
    // 初始加载 + 创建后刷新
    expect(listQueries).toHaveBeenCalledTimes(2);
    expect(pushSpy).toHaveBeenCalledWith("/ontology/queries/svc.db.top_users/view");
  });

  it("空 SQL 提交被阻断且不发起创建请求", async () => {
    const { wrapper } = await mountTab();

    await wrapper.find('[data-testid="create-query-button"]').trigger("click");
    await wrapper.find('[data-testid="create-query-name"] input').setValue("only-name");
    await wrapper.find('[data-testid="create-query-submit"]').trigger("click");
    await flushPromises();

    expect(wrapper.find('[data-testid="create-query-error"]').text()).toContain("SQL 为必填");
    expect(createQuery).not.toHaveBeenCalled();
  });
});
