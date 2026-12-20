import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent } from "vue";

import type { EdgeDetails, LineageGraphEdge, LineageGraphNode } from "@/ontology/api/om";
import LineageEdgeDrawer from "@/ontology/components/om/lineage/LineageEdgeDrawer.vue";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

const toastMocks = vi.hoisted(() => ({
  error: vi.fn(),
  info: vi.fn(),
}));

vi.mock("vue-sonner", () => ({
  toast: {
    error: toastMocks.error,
    info: toastMocks.info,
    success: vi.fn(),
    warning: vi.fn(),
  },
}));

const SelectStub = defineComponent({
  emits: ["update:modelValue"],
  name: "Select",
  props: { modelValue: { default: null, type: null }, options: { default: () => [], type: Array } },
  template: '<div class="select-stub" />',
});

const passthrough = { template: "<div><slot /></div>" };

function graphNode(id: string, fqn: string, columns: Array<{ name: string }>): LineageGraphNode {
  return {
    data: {
      columnsHavingLineage: [],
      entity: { columns, entityType: "table", fullyQualifiedName: fqn, id, name: id },
      hasIncomers: false,
      hasOutgoers: false,
      isDownstreamNode: false,
      isRootNode: false,
      isUpstreamNode: false,
      nodeId: id,
      paging: { entityDownstreamCount: 0, entityUpstreamCount: 0 },
    },
    id,
    position: { x: 0, y: 0 },
    type: "lineage",
  } as unknown as LineageGraphNode;
}

function mountDrawer() {
  return mount(LineageEdgeDrawer, {
    global: {
      stubs: {
        Drawer: passthrough,
        DrawerContent: passthrough,
        DrawerDescription: passthrough,
        DrawerHeader: passthrough,
        DrawerTitle: passthrough,
        Select: SelectStub,
      },
    },
  });
}

function seedEdge(details: Partial<EdgeDetails> = {}) {
  const store = useMetadataLineageStore();
  store.entityType = "table";
  store.entityFqn = "sample.ecommerce.orders";
  store.isEditMode = true;
  store.nodes = [
    graphNode("t1", "sample.ecommerce.orders", [{ name: "order_id" }, { name: "amount" }]),
    graphNode("t2", "sample.ecommerce.billing", [{ name: "bill_id" }, { name: "total" }]),
  ];
  store.edges = [
    {
      data: {
        fromEntity: { fullyQualifiedName: "sample.ecommerce.orders", id: "t1", type: "table" },
        source: "Manual",
        toEntity: { fullyQualifiedName: "sample.ecommerce.billing", id: "t2", type: "table" },
        ...details,
      },
      id: "t1->t2",
      source: "t1",
      target: "t2",
      type: "default",
    } as LineageGraphEdge,
  ];
  store.selectEdge(store.edges[0]);
  return store;
}

describe("LineageEdgeDrawer", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    toastMocks.error.mockReset();
    toastMocks.info.mockReset();
    vi.stubGlobal(
      "confirm",
      vi.fn(() => true)
    );
  });

  it("keeps the manual edge editable and commits description on blur", async () => {
    const store = seedEdge();
    const wrapper = mountDrawer();

    expect(wrapper.find("textarea").exists()).toBe(true);
    await wrapper.find("textarea").setValue("订单同步至账单");
    await wrapper.find("textarea").trigger("blur");
    await flushPromises();

    expect(store.editedEdgeKeys.has("t1->t2")).toBe(true);
    expect(store.edges[0].data.description).toBe("订单同步至账单");
    expect(wrapper.text()).toContain("编辑态修改仅在保存后生效");
  });

  it("adds and removes column mappings using column names", async () => {
    const store = seedEdge({ columns: [{ fromColumns: ["order_id"], toColumn: "bill_id" }] });
    const wrapper = mountDrawer();

    expect(wrapper.text()).toContain("order_id → bill_id");
    const selects = wrapper.findAllComponents({ name: "Select" });
    await selects[0].vm.$emit("update:modelValue", "amount");
    await selects[1].vm.$emit("update:modelValue", "total");
    const addButton = wrapper
      .findAll("button")
      .find((button) => button.text().includes("添加映射"));
    await addButton?.trigger("click");
    await flushPromises();

    expect(store.edges[0].data.columns).toEqual([
      { fromColumns: ["order_id"], toColumn: "bill_id" },
      { fromColumns: ["amount"], toColumn: "total" },
    ]);

    // 重复映射被拒绝
    await selects[0].vm.$emit("update:modelValue", "amount");
    await selects[1].vm.$emit("update:modelValue", "total");
    await addButton?.trigger("click");
    expect(toastMocks.info).toHaveBeenCalledWith("该列级映射已存在");
    expect(store.edges[0].data.columns).toHaveLength(2);

    // 移除第一行映射
    const removeButton = wrapper.find('button[title="移除该列级映射"]');
    await removeButton.trigger("click");
    await flushPromises();
    expect(store.edges[0].data.columns).toEqual([{ fromColumns: ["amount"], toColumn: "total" }]);
  });

  it("keeps pipeline authored edges read-only in edit mode", () => {
    const store = seedEdge({ source: "QueryLineage", pipeline: { id: "p1", type: "pipeline" } });
    const wrapper = mountDrawer();

    expect(wrapper.find("textarea").exists()).toBe(false);
    expect(wrapper.text()).toContain("采集管线撰写边");
    expect(wrapper.text()).not.toContain("删除这条血缘边");
    expect(store.editedEdgeKeys.size).toBe(0);
  });

  it("keeps manual edges with pipeline attribution editable in edit mode", () => {
    seedEdge({ pipeline: { id: "p1", type: "pipeline" } });
    const wrapper = mountDrawer();

    expect(wrapper.find("textarea").exists()).toBe(true);
    expect(wrapper.text()).toContain("删除这条血缘边");
  });

  it("removes an existing edge through the store after confirm", async () => {
    const store = seedEdge();
    const wrapper = mountDrawer();

    const deleteButton = wrapper
      .findAll("button")
      .find((button) => button.text().includes("删除这条血缘边"));
    await deleteButton?.trigger("click");
    await flushPromises();

    expect(store.edges).toHaveLength(0);
    expect(store.deletedEdgeRefs).toHaveLength(1);
    expect(store.deletedEdgeRefs[0].fromEntity.id).toBe("t1");
    expect(store.deletedEdgeRefs[0].toEntity.id).toBe("t2");
    expect(store.edgeDrawerOpen).toBe(false);
  });

  it("stays read-only outside edit mode", () => {
    const store = seedEdge();
    store.isEditMode = false;
    const wrapper = mountDrawer();

    expect(wrapper.find("textarea").exists()).toBe(false);
    expect(wrapper.text()).toContain("暂无描述");
    expect(wrapper.findAllComponents({ name: "Select" })).toHaveLength(0);
  });
});
