/**
 * 自定义属性 tab 组件单元测试（C2 任务 2.1/2.3）
 * payload 顶层键值读取 / 新增与删除 PATCH 载荷 / 重复键拒绝 / 空态
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  patchEntityByName: vi.fn(),
}));

vi.mock("@/ontology/api/governance/customProperties", () => ({
  listCustomPropertyDefinitions: vi.fn(),
}));

import DateInput from "@/components/common/form/date-input/DateInput.vue";
import Switch from "@/components/ui/switch/Switch.vue";
import { listCustomPropertyDefinitions } from "@/ontology/api/governance/customProperties";
import { patchEntityByName } from "@/ontology/api/shared/entityEngine";
import EntityCustomPropertiesTab from "@/ontology/components/detail/EntityCustomPropertiesTab.vue";

const entityFixture = {
  id: "e1",
  name: "orders",
  fullyQualifiedName: "pg.prod.orders",
  version: 2,
  serviceType: "Postgres",
  businessOwner: "数据团队",
  retentionDays: 30,
};

function mountTab(props: Record<string, unknown> = {}) {
  return mount(EntityCustomPropertiesTab, {
    props: {
      collection: "tables",
      fqn: "pg.prod.orders",
      entity: entityFixture,
      canEdit: true,
      ...props,
    },
  });
}

describe("EntityCustomPropertiesTab 自定义属性 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(patchEntityByName).mockResolvedValue({ id: "e1", version: 3 } as never);
  });

  it("读取 payload 顶层键值，系统结构键不视为自定义属性", () => {
    const wrapper = mountTab();
    expect(wrapper.find('[data-testid="custom-property-row-businessOwner"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="custom-property-row-retentionDays"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("数据团队");
    expect(wrapper.find('[data-testid="custom-property-row-id"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="custom-property-row-serviceType"]').exists()).toBe(false);
  });

  it("无自定义属性展示空态", () => {
    const wrapper = mountTab({ entity: { id: "e1", name: "x", serviceType: "Postgres" } });
    expect(wrapper.find('[data-testid="custom-properties-empty"]').exists()).toBe(true);
  });

  it("新增键值保存走 PATCH add，成功后抛 refreshed", async () => {
    const wrapper = mountTab();
    await wrapper.find('[data-testid="custom-property-key-input"] input').setValue("tier");
    await wrapper.find('[data-testid="custom-property-value-input"]').setValue("gold");
    await wrapper.find('[data-testid="custom-property-save"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "add", path: "/tier", value: "gold" },
    ]);
    expect(wrapper.emitted("refreshed")).toHaveLength(1);
  });

  it("重复键拒绝保存", async () => {
    const wrapper = mountTab();
    await wrapper.find('[data-testid="custom-property-key-input"] input').setValue("businessOwner");
    await wrapper.find('[data-testid="custom-property-value-input"]').setValue("x");
    await wrapper.find('[data-testid="custom-property-save"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="custom-property-error"]').text()).toContain("已存在");
  });

  it("标记删除后保存走 PATCH remove", async () => {
    const wrapper = mountTab();
    await wrapper.find('[data-testid="custom-property-remove-retentionDays"]').trigger("click");
    await wrapper.find('[data-testid="custom-property-save"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "remove", path: "/retentionDays" },
    ]);
  });

  it("canEdit=false 不渲染编辑入口", () => {
    const wrapper = mountTab({ canEdit: false });
    expect(wrapper.find('[data-testid="custom-property-save"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="custom-property-remove-businessOwner"]').exists()).toBe(
      false
    );
  });
});

const TYPED_DEFINITIONS = [
  {
    id: "d1",
    entityType: "table",
    name: "retentionDays",
    propertyType: { name: "int", config: {} },
  },
  { id: "d2", entityType: "table", name: "isCore", propertyType: { name: "boolean", config: {} } },
  {
    id: "d3",
    entityType: "table",
    name: "tier",
    propertyType: { name: "enum", config: { options: ["gold", "silver"] } },
  },
  { id: "d4", entityType: "table", name: "reviewDate", propertyType: { name: "date", config: {} } },
  { id: "d5", entityType: "table", name: "notes", propertyType: { name: "markdown", config: {} } },
  { id: "d6", entityType: "table", name: "slaHours", propertyType: { name: "int", config: {} } },
];

const typedEntityFixture = {
  id: "e1",
  name: "orders",
  fullyQualifiedName: "pg.prod.orders",
  serviceType: "Postgres",
  businessOwner: "数据团队",
  retentionDays: 30,
  isCore: false,
  tier: "silver",
  reviewDate: "2026-01-01",
  notes: "# 备注",
};

describe("EntityCustomPropertiesTab 结构化编辑（C10 余项 B3，组 4）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(patchEntityByName).mockResolvedValue({ id: "e1", version: 3 } as never);
    vi.mocked(listCustomPropertyDefinitions).mockResolvedValue(TYPED_DEFINITIONS as never);
  });

  function mountTypedTab(props: Record<string, unknown> = {}) {
    return mount(EntityCustomPropertiesTab, {
      props: {
        collection: "tables",
        fqn: "pg.prod.orders",
        entity: typedEntityFixture,
        canEdit: true,
        entityType: "table",
        ...props,
      },
    });
  }

  it("命中定义的键按型渲染控件，未命中键保持自由展示", async () => {
    const wrapper = mountTypedTab();
    await flushPromises();
    await flushPromises();
    // int → 数字 Input（当前值 30）
    const intInput = wrapper.find(
      '[data-testid="custom-property-edit-retentionDays"] input[type="number"]'
    );
    expect(intInput.exists()).toBe(true);
    expect((intInput.element as HTMLInputElement).value).toBe("30");
    // boolean → Switch
    expect(
      wrapper.find('[data-testid="custom-property-edit-isCore"]').findComponent(Switch).exists()
    ).toBe(true);
    // enum → Select（选项 gold/silver）
    const enumSelect = wrapper
      .find('[data-testid="custom-property-edit-tier"]')
      .findComponent({ name: "Select" });
    expect(enumSelect.exists()).toBe(true);
    expect(enumSelect.props("options")).toEqual([
      { label: "gold", value: "gold" },
      { label: "silver", value: "silver" },
    ]);
    // date → DateInput
    expect(
      wrapper
        .find('[data-testid="custom-property-edit-reviewDate"]')
        .findComponent(DateInput)
        .exists()
    ).toBe(true);
    // markdown → Textarea
    expect(wrapper.find('[data-testid="custom-property-edit-notes"] textarea').exists()).toBe(true);
    // 未命中定义：businessOwner 保持只读展示行（无编辑控件）
    expect(wrapper.find('[data-testid="custom-property-edit-businessOwner"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="custom-property-row-businessOwner"]').exists()).toBe(true);
    wrapper.unmount();
  });

  it("int 控件编辑保存走 PATCH replace 数值", async () => {
    const wrapper = mountTypedTab();
    await flushPromises();
    await flushPromises();
    const intInput = wrapper.find(
      '[data-testid="custom-property-edit-retentionDays"] input[type="number"]'
    );
    await intInput.setValue("45");
    await wrapper.find('[data-testid="custom-property-save"]').trigger("click");
    await flushPromises();
    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "replace", path: "/retentionDays", value: 45 },
    ]);
    wrapper.unmount();
  });

  it("boolean 切换与 enum 选择合并为多个 replace ops", async () => {
    const wrapper = mountTypedTab();
    await flushPromises();
    await flushPromises();
    const switchCtl = wrapper
      .find('[data-testid="custom-property-edit-isCore"]')
      .findComponent(Switch);
    switchCtl.vm.$emit("update:modelValue", true);
    await flushPromises();
    const enumSelect = wrapper
      .find('[data-testid="custom-property-edit-tier"]')
      .findComponent({ name: "Select" });
    enumSelect.vm.$emit("update:modelValue", "gold");
    await flushPromises();
    await wrapper.find('[data-testid="custom-property-save"]').trigger("click");
    await flushPromises();
    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "replace", path: "/isCore", value: true },
      { op: "replace", path: "/tier", value: "gold" },
    ]);
    wrapper.unmount();
  });

  it("新增行命中定义键走类型控件取值（int 为数值，不再 JSON 解析）", async () => {
    const wrapper = mountTypedTab();
    await flushPromises();
    await flushPromises();
    await wrapper.find('[data-testid="custom-property-key-input"] input').setValue("slaHours");
    await flushPromises();
    const typedInput = wrapper.find(
      '[data-testid="custom-property-new-typed"] input[type="number"]'
    );
    expect(typedInput.exists()).toBe(true);
    await typedInput.setValue("24");
    await wrapper.find('[data-testid="custom-property-save"]').trigger("click");
    await flushPromises();
    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "add", path: "/slaHours", value: 24 },
    ]);
    wrapper.unmount();
  });

  it("新增行未命中定义键保持自由输入 JSON 解析", async () => {
    const wrapper = mountTypedTab();
    await flushPromises();
    await flushPromises();
    await wrapper.find('[data-testid="custom-property-key-input"] input').setValue("freeKey");
    await wrapper.find('[data-testid="custom-property-value-input"]').setValue("7");
    await wrapper.find('[data-testid="custom-property-save"]').trigger("click");
    await flushPromises();
    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "add", path: "/freeKey", value: 7 },
    ]);
    wrapper.unmount();
  });

  it("定义面不可用时静默回退自由键值", async () => {
    vi.mocked(listCustomPropertyDefinitions).mockRejectedValue(new Error("down") as never);
    const wrapper = mountTypedTab();
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="custom-property-edit-retentionDays"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="custom-property-row-retentionDays"]').exists()).toBe(true);
    wrapper.unmount();
  });
});
