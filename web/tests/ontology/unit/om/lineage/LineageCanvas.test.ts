import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent } from "vue";

import type { LineageGraphNode } from "@/ontology/api/om";
import LineageCanvas from "@/ontology/components/om/lineage/LineageCanvas.vue";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

const VueFlowStub = defineComponent({
  emits: ["connect", "init", "nodesInitialized"],
  name: "VueFlow",
  props: { nodesConnectable: { default: false, type: Boolean } },
  template: "<div><slot /></div>",
});

const AddNodeDrawerStub = defineComponent({
  emits: ["select"],
  name: "LineageAddNodeDrawer",
  template: '<div data-testid="add-node-drawer" />',
});

describe("LineageCanvas", () => {
  let animationFrames: Map<number, FrameRequestCallback>;
  let nextFrameId: number;

  beforeEach(() => {
    setActivePinia(createPinia());
    animationFrames = new Map();
    nextFrameId = 1;
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      const frameId = nextFrameId;
      nextFrameId += 1;
      animationFrames.set(frameId, callback);
      return frameId;
    });
    vi.stubGlobal("cancelAnimationFrame", (frameId: number) => {
      animationFrames.delete(frameId);
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  async function flushAnimationFrames() {
    for (let frame = 0; frame < 2; frame += 1) {
      const callbacks = [...animationFrames.values()];
      animationFrames.clear();
      for (const callback of callbacks) {
        callback(0);
      }
      await flushPromises();
    }
  }

  it("fits after canvas init even when nodes initialize before the flow instance", async () => {
    const fitView = vi.fn();
    const store = useMetadataLineageStore();
    store.nodes = [
      {
        data: {
          columnsHavingLineage: [],
          entity: {
            entityType: "table",
            fullyQualifiedName: "sample.ecommerce.orders",
            id: "table-id",
            name: "orders",
          },
          nodeId: "table-id",
        },
        id: "table-id",
        position: { x: 0, y: 0 },
        type: "lineage",
      } as unknown as LineageGraphNode,
    ];
    const wrapper = mount(LineageCanvas, {
      global: {
        stubs: {
          Background: true,
          LineageControls: true,
          LineageAddNodeDrawer: AddNodeDrawerStub,
          MiniMap: true,
          VueFlow: VueFlowStub,
        },
      },
    });
    const vueFlow = wrapper.findComponent({ name: "VueFlow" });
    await vueFlow.vm.$emit("nodesInitialized");
    await vueFlow.vm.$emit("init", { fitView: fitView.mockResolvedValue(true) });
    await flushPromises();
    expect(fitView).not.toHaveBeenCalled();

    await flushAnimationFrames();

    expect(fitView).toHaveBeenCalledTimes(1);
    expect(fitView).toHaveBeenCalledWith({
      duration: 800,
      interpolate: "smooth",
      maxZoom: 0.8,
      padding: 0.2,
    });

    await vueFlow.vm.$emit("nodesInitialized");
    await flushPromises();
    await flushAnimationFrames();

    expect(fitView).toHaveBeenCalledTimes(1);
  });

  it("fits again after refreshing data with the same node count", async () => {
    const fitView = vi.fn();
    const store = useMetadataLineageStore();
    store.nodes = [
      {
        data: {
          columnsHavingLineage: [],
          entity: { fullyQualifiedName: "sample.orders" },
          nodeId: "table-id",
        },
        id: "table-id",
        position: { x: 0, y: 0 },
        type: "lineage",
      } as unknown as LineageGraphNode,
    ];
    const wrapper = mount(LineageCanvas, {
      global: {
        stubs: {
          Background: true,
          LineageControls: true,
          LineageAddNodeDrawer: AddNodeDrawerStub,
          MiniMap: true,
          VueFlow: VueFlowStub,
        },
      },
    });
    await wrapper
      .findComponent({ name: "VueFlow" })
      .vm.$emit("init", { fitView: fitView.mockResolvedValue(true) });
    await flushPromises();
    await flushAnimationFrames();
    fitView.mockClear();

    store.loading = true;
    await flushPromises();
    store.loading = false;
    await flushPromises();
    await flushAnimationFrames();

    expect(fitView).toHaveBeenCalledTimes(1);
    expect(fitView).toHaveBeenCalledWith({
      duration: 800,
      interpolate: "smooth",
      maxZoom: 0.8,
      padding: 0.2,
    });
  });

  function seedEditableGraph() {
    const store = useMetadataLineageStore();
    store.entityType = "table";
    store.entityFqn = "sample.ecommerce.orders";
    store.isEditMode = true;
    store.nodes = [
      {
        data: {
          columnsHavingLineage: [],
          entity: {
            entityType: "table",
            fullyQualifiedName: "sample.ecommerce.orders",
            id: "t1",
            name: "orders",
          },
          hasIncomers: false,
          hasOutgoers: false,
          isDownstreamNode: false,
          isRootNode: false,
          isUpstreamNode: false,
          nodeId: "t1",
          paging: { entityDownstreamCount: 0, entityUpstreamCount: 0 },
        },
        id: "t1",
        position: { x: 0, y: 0 },
        type: "lineage",
      } as unknown as LineageGraphNode,
      {
        data: {
          columnsHavingLineage: [],
          entity: {
            entityType: "table",
            fullyQualifiedName: "sample.ecommerce.customers",
            id: "t2",
            name: "customers",
          },
          hasIncomers: false,
          hasOutgoers: false,
          isDownstreamNode: false,
          isRootNode: false,
          isUpstreamNode: false,
          nodeId: "t2",
          paging: { entityDownstreamCount: 0, entityUpstreamCount: 0 },
        },
        id: "t2",
        position: { x: 0, y: 0 },
        type: "lineage",
      } as unknown as LineageGraphNode,
    ];
    return store;
  }

  it("connects nodes into a pending edge in edit mode and ignores column handles", async () => {
    const store = seedEditableGraph();
    const wrapper = mount(LineageCanvas, {
      global: {
        stubs: {
          Background: true,
          LineageControls: true,
          LineageAddNodeDrawer: AddNodeDrawerStub,
          MiniMap: true,
          VueFlow: VueFlowStub,
        },
      },
    });
    const vueFlow = wrapper.findComponent({ name: "VueFlow" });
    expect(vueFlow.props("nodesConnectable")).toBe(true);

    await vueFlow.vm.$emit("connect", {
      source: "t1",
      target: "t2",
      sourceHandle: null,
      targetHandle: null,
    });
    await flushPromises();
    expect(store.edges).toHaveLength(1);
    expect(store.edges[0]).toMatchObject({ id: "t1->t2", source: "t1", target: "t2" });
    expect(store.edges[0].data.source).toBe("Manual");
    expect(store.pendingEdgeIds.has("t1->t2")).toBe(true);

    await vueFlow.vm.$emit("connect", {
      source: "t1",
      target: "t2",
      sourceHandle: "col-a",
      targetHandle: "col-b",
    });
    await flushPromises();
    expect(store.edges).toHaveLength(1);
  });

  it("places the selected asset at the canvas centre and closes the add panel", async () => {
    const store = seedEditableGraph();
    store.addNodePanelOpen = true;
    const wrapper = mount(LineageCanvas, {
      global: {
        stubs: {
          Background: true,
          LineageControls: true,
          LineageAddNodeDrawer: AddNodeDrawerStub,
          MiniMap: true,
          VueFlow: VueFlowStub,
        },
      },
    });
    const vueFlow = wrapper.findComponent({ name: "VueFlow" });
    await vueFlow.vm.$emit("init", {
      fitView: vi.fn().mockResolvedValue(true),
      screenToFlowCoordinate: ({ x, y }: { x: number; y: number }) => ({ x, y }),
    });
    await flushPromises();

    const drawer = wrapper.findComponent({ name: "LineageAddNodeDrawer" });
    await drawer.vm.$emit("select", {
      entityType: "table",
      fullyQualifiedName: "sample.ecommerce.dims",
      id: "t9",
      name: "dims",
    });
    await flushPromises();

    expect(store.nodes.some((node) => node.id === "t9")).toBe(true);
    expect(store.pendingNodeIds.has("t9")).toBe(true);
    expect(store.addNodePanelOpen).toBe(false);
    const added = store.nodes.find((node) => node.id === "t9");
    expect(added?.position).toEqual({ x: -200, y: -33 });
  });
});
