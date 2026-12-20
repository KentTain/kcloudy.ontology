import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { EdgeDetails, LineageGraphEdge, LineageGraphNode } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
  toastError: vi.fn(),
  toastInfo: vi.fn(),
  toastSuccess: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  request: mocks.request,
}));

vi.mock("vue-sonner", () => ({
  toast: {
    error: mocks.toastError,
    info: mocks.toastInfo,
    success: mocks.toastSuccess,
    warning: vi.fn(),
  },
}));

function graphNode(id: string, fqn: string): LineageGraphNode {
  return {
    data: {
      columnsHavingLineage: [],
      entity: { entityType: "table", fullyQualifiedName: fqn, id, name: id },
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
  };
}

function entityEdge(
  source: string,
  target: string,
  details: Partial<EdgeDetails> = {}
): LineageGraphEdge {
  return {
    data: {
      fromEntity: { id: source, type: "table" },
      source: "Manual",
      toEntity: { id: target, type: "table" },
      ...details,
    },
    id: `${source}->${target}`,
    source,
    target,
    type: "default",
  };
}

function seedEditingGraph() {
  const store = useMetadataLineageStore();
  store.entityType = "table";
  store.entityFqn = "sample.ecommerce.orders";
  store.nodes = [
    graphNode("t1", "sample.ecommerce.orders"),
    graphNode("t2", "sample.ecommerce.customers"),
    graphNode("t3", "sample.ecommerce.billing"),
  ];
  store.edges = [entityEdge("t2", "t1")];
  store.isEditMode = true;
  return store;
}

describe("metadata lineage edit mode", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({});
    mocks.toastError.mockReset();
    mocks.toastInfo.mockReset();
    mocks.toastSuccess.mockReset();
    vi.stubGlobal(
      "confirm",
      vi.fn(() => true)
    );
  });

  it("guards edit entry by platform view and missing entity", () => {
    const store = useMetadataLineageStore();

    store.platformView = "Service";
    store.toggleEditMode();
    expect(store.isEditMode).toBe(false);
    expect(mocks.toastInfo).toHaveBeenCalled();

    store.platformView = "None";
    store.entityFqn = "";
    store.toggleEditMode();
    expect(store.isEditMode).toBe(false);

    store.entityFqn = "sample.ecommerce.orders";
    store.toggleEditMode();
    expect(store.isEditMode).toBe(true);
  });

  it("adds a searched asset as a pending node and rejects duplicates", () => {
    const store = seedEditingGraph();

    store.addLineageNode({
      entityType: "table",
      fullyQualifiedName: "sample.ecommerce.billing",
      id: "t3",
      name: "billing",
    });
    expect(store.nodes).toHaveLength(3);
    expect(store.pendingNodeIds.has("t3")).toBe(false);
    expect(mocks.toastInfo).toHaveBeenCalled();

    store.addLineageNode(
      { entityType: "table", fullyQualifiedName: "sample.ecommerce.dims", id: "t4", name: "dims" },
      { x: 120, y: 80 }
    );
    expect(store.nodes).toHaveLength(4);
    expect(store.nodes[3]).toMatchObject({
      id: "t4",
      position: { x: 120, y: 80 },
      type: "lineage",
    });
    expect(store.pendingNodeIds.has("t4")).toBe(true);
    expect(store.hasUnsavedLineageChanges).toBe(true);

    store.isEditMode = false;
    store.addLineageNode({
      entityType: "table",
      fullyQualifiedName: "sample.ecommerce.other",
      id: "t9",
      name: "other",
    });
    expect(store.nodes).toHaveLength(4);
  });

  it("connects nodes into a pending manual edge and opens the edge drawer", () => {
    const store = seedEditingGraph();

    const connected = store.connectLineageNodes({ source: "t1", target: "t3" });
    expect(connected).toBe(true);
    expect(store.edges).toHaveLength(2);
    const edge = store.edges[1];
    expect(edge.id).toBe("t1->t3");
    expect(edge.data.source).toBe("Manual");
    expect(edge.data.fromEntity).toMatchObject({ id: "t1", type: "table" });
    expect(edge.data.toEntity).toMatchObject({ id: "t3", type: "table" });
    expect(store.pendingEdgeIds.has(edge.id)).toBe(true);
    expect(store.selectedEdge?.id).toBe(edge.id);
    expect(store.edgeDrawerOpen).toBe(true);
  });

  it("rejects self loops and duplicate edges on connect", () => {
    const store = seedEditingGraph();

    expect(store.connectLineageNodes({ source: "t1", target: "t1" })).toBe(false);
    expect(mocks.toastError).toHaveBeenCalled();

    expect(store.connectLineageNodes({ source: "t2", target: "t1" })).toBe(false);
    expect(mocks.toastInfo).toHaveBeenCalled();
    expect(store.edges).toHaveLength(1);
  });

  it("marks existing edges as edited but keeps pending edges out of the edited set", () => {
    const store = seedEditingGraph();

    expect(store.updateLineageEdgeDetails("t2->t1", { description: "客户 → 订单" })).toBe(true);
    expect(store.editedEdgeKeys.has("t2->t1")).toBe(true);
    expect(store.edges[0].data.description).toBe("客户 → 订单");

    store.connectLineageNodes({ source: "t1", target: "t3" });
    expect(store.updateLineageEdgeDetails("t1->t3", { description: "订单 → 账单" })).toBe(true);
    expect(store.editedEdgeKeys.has("t1->t3")).toBe(false);
  });

  it("refuses to edit or delete pipeline authored edges but keeps manual edges editable", () => {
    const store = useMetadataLineageStore();
    store.entityType = "table";
    store.entityFqn = "sample.ecommerce.orders";
    store.nodes = [
      graphNode("t1", "sample.ecommerce.orders"),
      graphNode("t2", "sample.ecommerce.customers"),
    ];
    store.edges = [
      entityEdge("t2", "t1", { source: "QueryLineage", pipeline: { id: "p1", type: "pipeline" } }),
      entityEdge("t1", "t2"),
    ];
    store.isEditMode = true;

    // 管线撰写边（source 非 Manual）只读
    expect(store.updateLineageEdgeDetails("t2->t1", { description: "改" })).toBe(false);
    store.removeLineageEdge("t2->t1");
    expect(store.edges).toHaveLength(2);
    expect(mocks.toastInfo).toHaveBeenCalled();

    // 手工边即使带 pipeline 归因（OM 形态 PUT 推断）也可编辑
    expect(store.updateLineageEdgeDetails("t1->t2", { description: "改" })).toBe(true);
    expect(store.editedEdgeKeys.has("t1->t2")).toBe(true);
  });

  it("removes pending edges directly and records existing edges for deletion", () => {
    const store = seedEditingGraph();

    store.connectLineageNodes({ source: "t1", target: "t3" });
    store.removeLineageEdge("t1->t3");
    expect(store.edges).toHaveLength(1);
    expect(store.pendingEdgeIds.has("t1->t3")).toBe(false);
    expect(store.deletedEdgeRefs).toHaveLength(0);

    store.removeLineageEdge("t2->t1");
    expect(store.edges).toHaveLength(0);
    expect(store.deletedEdgeRefs).toEqual([
      {
        fromEntity: { fullyQualifiedName: "sample.ecommerce.customers", id: "t2", type: "table" },
        toEntity: { fullyQualifiedName: "sample.ecommerce.orders", id: "t1", type: "table" },
      },
    ]);
    expect(store.edgeDrawerOpen).toBe(false);
  });

  it("submits OM AddLineageRequest bodies and edge delete calls on save", async () => {
    const store = seedEditingGraph();

    store.removeLineageEdge("t2->t1");
    store.connectLineageNodes({ source: "t1", target: "t3" });
    store.updateLineageEdgeDetails("t1->t3", {
      columnsLineage: [{ fromColumns: ["order_id"], toColumn: "bill_id" }],
      description: "订单 → 账单",
    });

    const saved = await store.saveLineageChanges();
    expect(saved).toBe(true);
    expect(store.isEditMode).toBe(false);

    const calls = mocks.request.mock.calls;
    expect(calls).toHaveLength(4);

    const [deleteUrl, deleteInit] = calls[0];
    expect(deleteUrl).toBe("/api/v1/lineage/table/t2/table/t1");
    expect(deleteInit).toMatchObject({ method: "DELETE" });

    const [putUrl, putInit] = calls[1];
    expect(putUrl).toBe("/api/v1/lineage");
    expect(putInit).toMatchObject({ method: "PUT" });
    expect(JSON.parse(putInit.body)).toEqual({
      edge: {
        fromEntity: { fullyQualifiedName: "sample.ecommerce.orders", id: "t1", type: "table" },
        lineageDetails: {
          columnsLineage: [{ fromColumns: ["order_id"], toColumn: "bill_id" }],
          description: "订单 → 账单",
          source: "Manual",
        },
        toEntity: { fullyQualifiedName: "sample.ecommerce.billing", id: "t3", type: "table" },
      },
    });

    // 保存成功后按当前实体重载（getLineage + 资产详情）
    const reloadUrls = calls.map(([url]) => String(url));
    expect(reloadUrls.some((url) => String(url).startsWith("/api/v1/lineage/getLineage"))).toBe(
      true
    );
    expect(store.pendingEdgeIds.size).toBe(0);
    expect(store.deletedEdgeRefs).toHaveLength(0);
  });

  it("keeps edit mode and reports failures when a save call rejects", async () => {
    const store = seedEditingGraph();

    store.removeLineageEdge("t2->t1");
    store.connectLineageNodes({ source: "t1", target: "t3" });
    mocks.request.mockImplementation((_url: string, init?: { method?: string }) =>
      init?.method === "PUT" ? Promise.reject(new Error("列归属校验失败")) : Promise.resolve({})
    );

    const saved = await store.saveLineageChanges();
    expect(saved).toBe(false);
    expect(store.isEditMode).toBe(true);
    expect(store.savingLineage).toBe(false);
    expect(mocks.toastError).toHaveBeenCalledWith(expect.stringContaining("列归属校验失败"));
  });

  it("exits edit mode without requests when nothing changed on save", async () => {
    const store = seedEditingGraph();

    const saved = await store.saveLineageChanges();
    expect(saved).toBe(true);
    expect(store.isEditMode).toBe(false);
    expect(mocks.request).not.toHaveBeenCalled();
  });

  it("reloads lineage and resets state on cancel, honouring the confirm gate", async () => {
    const store = seedEditingGraph();

    store.connectLineageNodes({ source: "t1", target: "t3" });
    vi.stubGlobal(
      "confirm",
      vi.fn(() => false)
    );
    await store.cancelLineageEditing();
    expect(store.isEditMode).toBe(true);
    expect(mocks.request).not.toHaveBeenCalled();

    vi.stubGlobal(
      "confirm",
      vi.fn(() => true)
    );
    await store.cancelLineageEditing();
    expect(store.isEditMode).toBe(false);
    expect(store.pendingEdgeIds.size).toBe(0);
    const reloadUrls = mocks.request.mock.calls.map(([url]) => String(url));
    expect(reloadUrls.some((url) => String(url).startsWith("/api/v1/lineage/getLineage"))).toBe(
      true
    );
  });

  it("blocks graph rebuilding actions while editing", async () => {
    const store = seedEditingGraph();

    await store.loadDirectionalLineage("upstream", store.nodes[0].data.entity);
    await expect(store.loadMoreLineage(store.nodes[0].data.entity)).resolves.toBe(false);
    await store.redrawLineage();
    await store.loadEntityLineageByPlatformView("Service");
    expect(store.platformView).toBe("None");
    expect(mocks.request).not.toHaveBeenCalled();
    expect(mocks.toastInfo).toHaveBeenCalled();
  });
});
