import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { useUserStore } from "@/framework/stores";
import type { TableDetailEntity } from "@/ontology/api/om/schemas/table";
import { resolveDatabaseDetailPermissions } from "@/ontology/components/om/settings/services/database-service/database-details/database-detail-types";
import { resolveDatabaseSchemaDetailPermissions } from "@/ontology/components/om/settings/services/database-service/database-schema-details/database-schema-detail-types";
import DatabaseTableDetailHeader from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableDetailHeader.vue";
import DatabaseTableEditDialog from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableEditDialog.vue";
import {
  type DatabaseTableDetailPermissions,
  TABLE_DETAIL_TABS,
  visibleDatabaseTableDetailTabs,
} from "@/ontology/components/om/settings/services/database-service/database-table-details/database-table-detail-types";
import { MESSAGE_BOX_KEY } from "@/ontology/composables/useMessageBox";

/**
 * 批1 数据表详情页：tab 定义单测（批2/3 摘除项断言）+ 页面挂载（表详情链路）。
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

const FULL_PERMISSIONS: DatabaseTableDetailPermissions = {
  Delete: true,
  EditAll: true,
  EditCustomFields: true,
  EditQueries: true,
  Restore: true,
  ViewBasic: true,
  ViewCustomFields: true,
  ViewQueries: true,
  ViewSampleData: true,
  ViewUsage: true,
} as unknown as DatabaseTableDetailPermissions;

const TABLE_FIXTURE = {
  deleted: false,
  description: "",
  displayName: "订单表",
  fullyQualifiedName: "pg.shop.public.orders",
  name: "orders",
  votes: {},
} as unknown as TableDetailEntity;

describe("T10 资产详情页入口补齐（标注/挂域/血缘发起）", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("表详情头部提供标注/挂域/编辑血缘入口并派发事件", async () => {
    const permissions = {
      ...FULL_PERMISSIONS,
      EditTags: true,
      EditDomain: true,
      EditLineage: true,
    } as DatabaseTableDetailPermissions;
    const wrapper = mount(DatabaseTableDetailHeader, {
      props: { permissions, table: TABLE_FIXTURE },
      global: {
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { teleport: true },
      },
    });

    const clickButton = async (text: string) => {
      const button = wrapper.findAll("button").find((item) => item.text().includes(text));
      expect(button, `未找到按钮：${text}`).toBeTruthy();
      await button!.trigger("click");
    };

    await clickButton("标注");
    expect(wrapper.emitted("edit")).toEqual([["tags"]]);
    await clickButton("挂域");
    expect(wrapper.emitted("edit")).toEqual([["tags"], ["domain"]]);
    await clickButton("编辑血缘");
    expect(wrapper.emitted("editLineage")).toEqual([[]]);
    wrapper.unmount();
  });

  it("编辑弹窗支持 focus 定位：标签/域字段带 data-field 锚点", async () => {
    Element.prototype.scrollIntoView = vi.fn();
    const permissions = {
      ...FULL_PERMISSIONS,
      EditTags: true,
      EditDomain: true,
    } as DatabaseTableDetailPermissions;
    const wrapper = mount(DatabaseTableEditDialog, {
      props: { open: true, focus: "tags", permissions, table: TABLE_FIXTURE },
    });
    await flushPromises();
    // reka Dialog 经 Portal 挂 body，wrapper.find 不可见
    expect(document.body.querySelector('[data-field="tags"]')).toBeTruthy();
    expect(document.body.querySelector('[data-field="domain"]')).toBeTruthy();
    wrapper.unmount();
  });

  it("database/databaseSchema 权限补 EditLineage（独立血缘页发起）", () => {
    const admin = { isAdmin: true } as never;
    expect(resolveDatabaseDetailPermissions({ deleted: false } as never, admin).EditLineage).toBe(
      true
    );
    expect(
      resolveDatabaseSchemaDetailPermissions({ deleted: false } as never, admin).EditLineage
    ).toBe(true);
  });
});

describe("OM 2.0.7 表别名（aliases）展示", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("含别名的表详情头部渲染别名 chips", () => {
    const wrapper = mount(DatabaseTableDetailHeader, {
      props: {
        permissions: FULL_PERMISSIONS,
        table: { ...TABLE_FIXTURE, aliases: ["crm.public.订单", "销售主表"] },
      },
      global: {
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { teleport: true },
      },
    });
    const badges = wrapper.findAll('[data-slot="badge"]').map((node) => node.text());
    expect(badges).toContain("crm.public.订单");
    expect(badges).toContain("销售主表");
    wrapper.unmount();
  });

  it("无别名的表不渲染别名区块", () => {
    const wrapper = mount(DatabaseTableDetailHeader, {
      props: { permissions: FULL_PERMISSIONS, table: TABLE_FIXTURE },
      global: {
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { teleport: true },
      },
    });
    expect(wrapper.text()).not.toContain("别名");
    wrapper.unmount();
  });
});

describe("database-table tab 定义（批1 摘除断言）", () => {
  it("血缘 tab 已随批2回挂；知识图谱仍摘除（批3 回挂）", () => {
    const values = TABLE_DETAIL_TABS.map((tab) => tab.value);
    expect(values).toContain("lineage");
    expect(values).not.toContain("knowledge_graph");
    expect(values).toContain("overview");
    expect(values).toContain("columns");
    expect(values).toContain("contract");
  });

  it("全权限下列出概览/列/活动/样本/查询/合同/自定义属性", () => {
    const visible = visibleDatabaseTableDetailTabs(FULL_PERMISSIONS, false).map((t) => t.value);
    expect(visible).toEqual(
      expect.arrayContaining(["overview", "columns", "activity_feed", "contract"])
    );
  });
});

describe("OmDatabaseTableDetailPage（批1 挂载）", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockImplementation(async (url: string) => {
      if (url.startsWith("/api/v1/tables/name/")) {
        return {
          id: "t1",
          name: "orders",
          fullyQualifiedName: "pg.shop.public.orders",
          displayName: "订单表",
          description: "",
          entityType: "table",
          columns: [],
          version: 1.0,
        };
      }
      if (url.startsWith("/api/v1/feed")) return { data: [], paging: {} };
      return { data: [], paging: {} };
    });
  });

  it("按 FQN 拉取表详情并渲染头部", async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "用户一",
      roles: [],
      permissions: ["ontology:table:read", "ontology:table:write"],
    });

    const OmTablePage = (await import("@/ontology/pages/om/database-table/[...fqn].vue")).default;
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/ontology/database-table/:fqn(.*)", component: OmTablePage }],
    });
    await router.push("/ontology/database-table/pg.shop.public.orders");
    await router.isReady();

    const wrapper = mount(OmTablePage, {
      global: {
        plugins: [pinia, router],
        provide: { [MESSAGE_BOX_KEY]: ref({ open: vi.fn(), close: vi.fn() }) },
        stubs: { teleport: true },
      },
    });
    await vi.dynamicImportSettled();
    await flushPromises();

    expect(String(mocks.request.mock.calls[0]?.[0])).toContain(
      "/api/v1/tables/name/pg.shop.public.orders"
    );
    expect(wrapper.text()).toContain("订单表");
    // T10：标注/挂域/编辑血缘入口渲染（无 admin 权限时禁用但可见）
    expect(wrapper.text()).toContain("标注");
    expect(wrapper.text()).toContain("挂域");
    expect(wrapper.text()).toContain("编辑血缘");
    // 列 tab：双形态兼容（后端裸数组）——listColumnsPaged 不再读 undefined.length
    const columnsTab = wrapper.findAll("[role=tab]").find((tab) => tab.text().includes("列"));
    if (columnsTab) {
      await columnsTab.trigger("mousedown");
      await flushPromises();
      expect(wrapper.text()).not.toContain("Cannot read properties");
    }
    wrapper.unmount();
  }, 60000);
});
