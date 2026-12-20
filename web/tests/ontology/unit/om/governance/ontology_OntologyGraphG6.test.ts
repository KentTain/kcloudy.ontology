import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

import OntologyGraphG6 from "@/ontology/components/om/governance/ontology/OntologyGraphG6.vue";

const graphMock = vi.hoisted(() => ({
  autoResolveRender: true,
  instances: [] as Array<{ destroyed: boolean }>,
  pendingRenders: [] as Array<() => void>,
}));

vi.mock("@vueuse/core", () => ({
  useResizeObserver: vi.fn(),
}));

vi.mock("vue-sonner", () => ({
  toast: { error: vi.fn() },
}));

vi.mock("@antv/g6", () => {
  class RectCombo {
    protected drawKeyShape() {
      return {};
    }

    protected getKeySize() {
      return [0, 0];
    }

    protected getKeyStyle() {
      return {};
    }

    protected getLabelStyle() {
      return {};
    }
  }

  class Graph {
    destroyed = false;
    private data: {
      combos?: unknown[];
      edges?: unknown[];
      nodes?: Array<{ id: string; style?: Record<string, unknown> }>;
    };

    constructor(options: { data?: Graph["data"] }) {
      this.data = options.data ?? {};
      graphMock.instances.push(this);
    }

    destroy() {
      this.destroyed = true;
    }

    draw() {
      return Promise.resolve();
    }

    fitView() {
      return Promise.resolve();
    }

    getCanvas() {
      return { getSize: () => [800, 600] };
    }

    getCanvasCenter() {
      return [400, 300];
    }

    getComboData() {
      return this.data.combos ?? [];
    }

    getEdgeData() {
      return this.data.edges ?? [];
    }

    getElementPosition(id: string) {
      const node = this.data.nodes?.find((item) => item.id === id);
      return [Number(node?.style?.x ?? 0), Number(node?.style?.y ?? 0)];
    }

    getNodeData() {
      return this.data.nodes ?? [];
    }

    getZoom() {
      return 1;
    }

    on() {}

    render() {
      if (graphMock.autoResolveRender) {
        return Promise.resolve();
      }
      return new Promise<void>((resolve) => graphMock.pendingRenders.push(resolve));
    }

    setData(data: Graph["data"]) {
      this.data = data;
    }

    setElementZIndex() {
      return Promise.resolve();
    }

    setOptions() {}

    updateNodeData() {}

    zoomTo() {
      return Promise.resolve();
    }
  }

  return {
    CanvasEvent: { CLICK: "canvas:click" },
    EdgeEvent: { CLICK: "edge:click" },
    Graph,
    GraphEvent: { AFTER_TRANSFORM: "aftertransform" },
    NodeEvent: { CLICK: "node:click", DBLCLICK: "node:dblclick", DRAG_END: "node:dragend" },
    RectCombo,
    register: vi.fn(),
  };
});

const data = {
  edges: [],
  nodes: [
    {
      glossaryId: "glossary-1",
      group: "业务术语",
      id: "term-1",
      label: "客户",
      type: "glossaryTerm" as const,
    },
  ],
};

const settings = {
  layout: "hierarchical" as const,
  showEdgeLabels: true,
};

describe("OntologyGraphG6", () => {
  it("serializes graph rendering when switching from model to data and back", async () => {
    graphMock.autoResolveRender = true;
    graphMock.instances.length = 0;
    graphMock.pendingRenders.length = 0;

    const wrapper = mount(OntologyGraphG6, {
      props: {
        data,
        explorationMode: "model",
        glossaryColorMap: {},
        settings,
      },
    });
    await flushPromises();

    graphMock.autoResolveRender = false;
    await wrapper.setProps({ explorationMode: "data" });
    await flushPromises();
    expect(graphMock.pendingRenders).toHaveLength(1);

    await wrapper.setProps({ explorationMode: "model" });
    await flushPromises();
    expect(graphMock.pendingRenders).toHaveLength(1);

    graphMock.pendingRenders.shift()?.();
    await flushPromises();
    expect(graphMock.pendingRenders).toHaveLength(1);

    graphMock.pendingRenders.shift()?.();
    await flushPromises();

    const latestGraph = graphMock.instances.at(-1);
    expect(latestGraph?.destroyed).toBe(false);
    expect(graphMock.pendingRenders).toHaveLength(0);

    wrapper.unmount();
  });
});
