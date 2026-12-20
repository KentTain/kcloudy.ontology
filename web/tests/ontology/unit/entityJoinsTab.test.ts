/**
 * EntityJoinsTab 连接 tab 单元测试
 * OM TableJoins 读形状合并展示（columnJoins + directTableJoins 表级直并行）/
 * 旧形状兼容 / 写面发当日增量对（服务端按列/表对合并，禁全量重发）
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityDataPlane", () => ({
  putTableJoins: vi.fn(async () => ({})),
}));
vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn(
    (error: { response?: { data?: { detail?: string } } }, fallback: string) =>
      error?.response?.data?.detail ?? fallback
  ),
}));

import { notifyError } from "@/framework/utils/feedback";
import { putTableJoins } from "@/ontology/api/shared/entityDataPlane";
import EntityJoinsTab from "@/ontology/components/detail/EntityJoinsTab.vue";

const ENTITY_BASE = {
  id: "e1",
  name: "orders",
  fullyQualifiedName: "pg.prod.public.orders",
  payload: {},
};

function mountTab(entity: Record<string, unknown>) {
  return mount(EntityJoinsTab, {
    props: { collection: "tables", entityType: "table", entity: entity as never },
  });
}

function listRows(wrapper: ReturnType<typeof mountTab>) {
  return wrapper.findAll("[data-testid=joins-list] > li").map((li) => li.text());
}

describe("EntityJoinsTab 连接 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("OM 读形状：columnJoins 与 directTableJoins 合并展示，表级直连独立行", () => {
    const wrapper = mountTab({
      ...ENTITY_BASE,
      joins: {
        startDate: "2026-10-14",
        dayCount: 30,
        columnJoins: [
          {
            columnName: "user_id",
            joinedWith: [{ fullyQualifiedName: "pg.prod.public.users", joinCount: 12 }],
          },
        ],
        directTableJoins: [{ fullyQualifiedName: "pg.prod.public.payments", joinCount: 3 }],
      },
    });
    const rows = listRows(wrapper);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toContain("user_id");
    expect(rows[0]).toContain("pg.prod.public.users");
    expect(rows[0]).toContain("×12");
    expect(rows[1]).toContain("(表级直连)");
    expect(rows[1]).toContain("pg.prod.public.payments");
  });

  it("旧形状兼容：{joins: [...]} 直接展示", () => {
    const wrapper = mountTab({
      ...ENTITY_BASE,
      joins: {
        joins: [{ columnName: "id", joinedWith: [{ fullyQualifiedName: "x.y", joinCount: 2 }] }],
      },
    });
    expect(listRows(wrapper)[0]).toContain("id");
  });

  it("无 joins 显示空态", () => {
    const wrapper = mountTab({ ...ENTITY_BASE });
    expect(wrapper.find("[data-testid=joins-empty]").exists()).toBe(true);
  });

  it("写面发当日增量对：startDate 本地日期 + joinCount 1，不重发历史", async () => {
    const wrapper = mountTab({ ...ENTITY_BASE });
    await wrapper.find("[data-testid=add-join]").trigger("click");
    const inputs = wrapper.findAll("[data-testid=join-form] input");
    await inputs[0].setValue("user_id");
    await inputs[1].setValue("pg.prod.public.users");
    await wrapper.find("[data-testid=save-join]").trigger("click");
    await flushPromises();

    expect(putTableJoins).toHaveBeenCalledTimes(1);
    const [, body] = vi.mocked(putTableJoins).mock.calls[0];
    const today = new Date();
    const expectedDate = `${today.getFullYear()}-${`${today.getMonth() + 1}`.padStart(2, "0")}-${`${today.getDate()}`.padStart(2, "0")}`;
    expect(body).toEqual({
      startDate: expectedDate,
      columnJoins: [
        {
          columnName: "user_id",
          joinedWith: [{ fullyQualifiedName: "pg.prod.public.users", joinCount: 1 }],
        },
      ],
    });
    expect(wrapper.emitted("refresh")).toHaveLength(1);
  });

  it("列名或对端缺失时不发请求", async () => {
    const wrapper = mountTab({ ...ENTITY_BASE });
    await wrapper.find("[data-testid=add-join]").trigger("click");
    await wrapper.find("[data-testid=save-join]").trigger("click");
    await flushPromises();

    expect(putTableJoins).not.toHaveBeenCalled();
    expect(notifyError).toHaveBeenCalled();
  });
});
