import { defineStore } from "pinia";
import { toast } from "vue-sonner";

import {
  type ColumnLineage,
  type EdgeDetails,
  type FkCandidatesResponse,
  type FkConfirmPayload,
  type FkConfirmResponse,
  type LineageConfig,
  type LineageData,
  type LineageDirection,
  type LineageEdgeEndpointRef,
  type LineageGraphEdge,
  type LineageGraphNode,
  type LineageNodeData,
  type LineagePlatformView,
  type MetadataAsset,
  metadataClient,
  type SearchQueryFilter,
} from "@/ontology/api/om";
import { isMetadataAssetType } from "@/ontology/api/om/models/metadata-asset";
import { nodeId, toLineageGraph } from "@/ontology/components/om/lineage/lineage-layout";

interface LineageState {
  addNodePanelOpen: boolean;
  config: LineageConfig;
  dataQualityLineage?: LineageData;
  deletedEdgeRefs: Array<{ fromEntity: LineageEdgeEndpointRef; toEntity: LineageEdgeEndpointRef }>;
  editedEdgeKeys: Set<string>;
  edgeDrawerOpen: boolean;
  edges: LineageGraphEdge[];
  entity?: MetadataAsset;
  entityFqn: string;
  entityType: string;
  error: string;
  fkCandidates?: FkCandidatesResponse;
  fkCandidatesLoading: boolean;
  fkConfirming: boolean;
  graphRootFqn: string;
  isColumnLineageEnabled: boolean;
  isDataObservabilityEnabled: boolean;
  isEditMode: boolean;
  lineageData?: LineageData;
  loading: boolean;
  nodeEditDirty: boolean;
  nodeEditSaving: boolean;
  nodes: LineageGraphNode[];
  pendingEdgeIds: Set<string>;
  pendingNodeIds: Set<string>;
  platformView: LineagePlatformView;
  quickFilters: SearchQueryFilter | undefined;
  rawEdges: EdgeDetails[];
  rawNodes: LineageNodeData[];
  savingLineage: boolean;
  selectedEdge?: LineageGraphEdge;
  selectedNode?: LineageGraphNode;
  traceEdges: Set<string>;
  traceNodes: Set<string>;
}

const DEFAULT_CONFIG: LineageConfig = {
  downstreamDepth: 1,
  nodesPerLayer: 50,
  pipelineViewMode: "node",
  upstreamDepth: 1,
};

function rawDataFromGraph(nodes: LineageNodeData[], edges: EdgeDetails[]): LineageData {
  return {
    downstreamEdges: Object.fromEntries(edges.map((edge, index) => [`edge-${index}`, edge])),
    edges,
    nodes: Object.fromEntries(
      nodes.map((node) => [
        node.fullyQualifiedName ?? node.id ?? node.name,
        { entity: node, paging: node.paging },
      ])
    ),
    upstreamEdges: {},
  };
}

function edgeRecord(edges: LineageData["downstreamEdges"] | undefined) {
  return Array.isArray(edges)
    ? Object.fromEntries(edges.map((edge, index) => [`edge-${index}`, edge]))
    : (edges ?? {});
}

function nodeRecord(nodes: LineageData["nodes"] | undefined) {
  return Array.isArray(nodes)
    ? Object.fromEntries(
        nodes.map((node) => [
          node.fullyQualifiedName ?? node.id ?? node.name,
          { entity: node, paging: node.paging },
        ])
      )
    : (nodes ?? {});
}

function mergeLineageData(base: LineageData | undefined, next: LineageData): LineageData {
  const mergedEdges = {
    ...edgeRecord(base?.edges),
    ...edgeRecord(next.edges),
  };

  return {
    downstreamEdges: {
      ...edgeRecord(base?.downstreamEdges),
      ...edgeRecord(next.downstreamEdges),
    },
    edges: Object.values(mergedEdges),
    nodes: {
      ...nodeRecord(base?.nodes),
      ...nodeRecord(next.nodes),
    },
    upstreamEdges: {
      ...edgeRecord(base?.upstreamEdges),
      ...edgeRecord(next.upstreamEdges),
    },
  };
}

function markNodeExpanded(
  data: LineageData,
  fqn: string,
  direction: LineageDirection
): LineageData {
  const nodes = nodeRecord(data.nodes);
  const updatedNodes = Object.fromEntries(
    Object.entries(nodes).map(([key, value]) => {
      const lineageNode =
        value && typeof value === "object" && "entity" in value
          ? value
          : { entity: value as LineageNodeData };
      if (lineageNode.entity.fullyQualifiedName !== fqn) {
        return [key, value];
      }

      return [
        key,
        {
          ...lineageNode,
          entity: {
            ...lineageNode.entity,
            downstreamExpandPerformed:
              direction === "downstream" ? true : lineageNode.entity.downstreamExpandPerformed,
            upstreamExpandPerformed:
              direction === "upstream" ? true : lineageNode.entity.upstreamExpandPerformed,
          },
        },
      ];
    })
  );

  return {
    ...data,
    nodes: updatedNodes,
  };
}

function connectedIds(startId: string, edges: LineageGraphEdge[], direction: LineageDirection) {
  const visited = new Set<string>();
  const queue = [startId];

  while (queue.length > 0) {
    const current = queue.shift();
    if (!current) {
      continue;
    }
    edges
      .filter((edge) =>
        direction === "downstream" ? edge.source === current : edge.target === current
      )
      .forEach((edge) => {
        const nextId = direction === "downstream" ? edge.target : edge.source;
        if (nextId === startId || visited.has(nextId)) {
          return;
        }
        visited.add(nextId);
        queue.push(nextId);
      });
  }

  return visited;
}

function getErrorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

function isSameEntity(left: MetadataAsset, right: MetadataAsset) {
  if (left.id && right.id) {
    return left.id === right.id;
  }
  const leftType = String(left.entityType ?? left.type ?? "");
  const rightType = String(right.entityType ?? right.type ?? "");
  return Boolean(
    left.fullyQualifiedName &&
      left.fullyQualifiedName === right.fullyQualifiedName &&
      leftType === rightType
  );
}

function edgeEndpointRef(entity?: LineageNodeData): LineageEdgeEndpointRef | undefined {
  if (!entity) {
    return undefined;
  }
  const id = entity.id || entity.fullyQualifiedName || entity.name;
  if (!id) {
    return undefined;
  }
  return {
    fullyQualifiedName: entity.fullyQualifiedName,
    id,
    type: String(entity.entityType ?? entity.type ?? "entity"),
  };
}

function edgeEndpointLabel(endpoint: LineageEdgeEndpointRef) {
  return endpoint.fullyQualifiedName || endpoint.id || "未知实体";
}

/** 管线撰写边（source 非 Manual）只读；OM 形态 PUT 会给手工边归因 pipeline 引用，但 source=Manual 仍属手工边可编辑 */
function isPipelineAuthoredEdge(edge: LineageGraphEdge) {
  const source = edge.data.source;
  return Boolean(source && source !== "Manual");
}

function isEntityEdge(edge: LineageGraphEdge) {
  return !edge.id.startsWith("column-");
}

function mergePersistedEntity<T extends MetadataAsset>(current: T, saved: MetadataAsset): T {
  return {
    ...current,
    ...saved,
    entityType: saved.entityType ?? current.entityType,
    fullyQualifiedName: saved.fullyQualifiedName ?? current.fullyQualifiedName,
    id: saved.id ?? current.id,
    name: saved.name ?? current.name,
    type: saved.type ?? current.type,
  };
}

function updateLineageDataEntity(
  data: LineageData | undefined,
  saved: MetadataAsset
): LineageData | undefined {
  if (!data?.nodes) {
    return data;
  }
  if (Array.isArray(data.nodes)) {
    return {
      ...data,
      nodes: data.nodes.map((node) =>
        isSameEntity(node, saved) ? mergePersistedEntity(node, saved) : node
      ),
    };
  }
  return {
    ...data,
    nodes: Object.fromEntries(
      Object.entries(data.nodes).map(([key, value]) => {
        const wrapped = value && typeof value === "object" && "entity" in value;
        const current = wrapped ? value.entity : (value as LineageNodeData);
        if (!isSameEntity(current, saved)) {
          return [key, value];
        }
        return wrapped
          ? [key, { ...value, entity: mergePersistedEntity(current, saved) }]
          : [key, mergePersistedEntity(current, saved)];
      })
    ),
  };
}

function canLeaveNodeEdit(state: Pick<LineageState, "nodeEditDirty" | "nodeEditSaving">) {
  if (state.nodeEditSaving) {
    return false;
  }
  return !state.nodeEditDirty || globalThis.confirm("有未保存的节点修改，确定放弃吗？");
}

function exclusionFilter(): SearchQueryFilter {
  return {
    query: {
      bool: {
        must_not: [
          { term: { entityType: "glossaryTerm" } },
          { term: { entityType: "tag" } },
          { term: { entityType: "dataProduct" } },
          { term: { entityType: "knowledgePage" } },
        ],
      },
    },
  };
}

function mergeQueryFilters(
  left?: SearchQueryFilter,
  right?: SearchQueryFilter
): SearchQueryFilter | undefined {
  const must = [
    ...(Array.isArray(left?.query?.bool?.must) ? left.query.bool.must : []),
    ...(Array.isArray(right?.query?.bool?.must) ? right.query.bool.must : []),
  ];
  const mustNot = [
    ...(Array.isArray(left?.query?.bool?.must_not) ? left.query.bool.must_not : []),
    ...(Array.isArray(right?.query?.bool?.must_not) ? right.query.bool.must_not : []),
  ];

  return must.length || mustNot.length
    ? {
        query: {
          bool: {
            must,
            must_not: mustNot,
          },
        },
      }
    : undefined;
}

export const useMetadataLineageStore = defineStore("metadata-lineage", {
  actions: {
    async applyGraph(data: LineageData, rootFqn?: string) {
      this.graphRootFqn = rootFqn ?? "";
      this.lineageData = data;
      const graph = await toLineageGraph(data, rootFqn, this.config.pipelineViewMode, {
        columnLineageEnabled: this.isColumnLineageEnabled,
        dataQualityLineage: this.isDataObservabilityEnabled ? this.dataQualityLineage : undefined,
      });
      this.nodes = graph.nodes;
      this.edges = graph.edges;
      this.rawEdges = graph.rawEdges;
      this.rawNodes = graph.rawNodes;
      this.clearSelection(true);
    },
    clearSelection(force = false) {
      if (!force && !canLeaveNodeEdit(this)) {
        return false;
      }
      this.selectedEdge = undefined;
      this.selectedNode = undefined;
      this.edgeDrawerOpen = false;
      this.nodeEditDirty = false;
      this.nodeEditSaving = false;
      this.traceEdges = new Set();
      this.traceNodes = new Set();
      return true;
    },
    async collapseLineage(node: LineageNodeData, direction: LineageDirection) {
      if (this.isEditMode) {
        toast.info("编辑态下暂不支持折叠血缘，请先保存或取消");
        return;
      }
      const startId = nodeId(node);
      if (!startId) {
        return;
      }

      const entityEdges = this.edges.filter((edge) => !edge.id.startsWith("column-"));
      const removableIds = connectedIds(startId, entityEdges, direction);
      if (removableIds.size === 0) {
        return;
      }

      const remainingNodes = this.nodes
        .filter((item) => !removableIds.has(item.id))
        .map((item) => ({
          ...item.data.entity,
          downstreamExpandPerformed:
            item.id === startId && direction === "downstream"
              ? false
              : item.data.entity.downstreamExpandPerformed,
          upstreamExpandPerformed:
            item.id === startId && direction === "upstream"
              ? false
              : item.data.entity.upstreamExpandPerformed,
        }));
      const remainingNodeIds = new Set(remainingNodes.map(nodeId));
      const remainingEdges = entityEdges
        .filter((edge) => remainingNodeIds.has(edge.source) && remainingNodeIds.has(edge.target))
        .map((edge) => edge.data);

      await this.applyGraph(
        rawDataFromGraph(remainingNodes, remainingEdges),
        this.graphRootFqn || this.entityFqn || undefined
      );
    },
    async exportCsv() {
      if (!this.entityFqn) {
        toast.info("平台血缘暂只支持 PNG 导出");
        return;
      }
      try {
        await metadataClient.api.lineage.exportLineageAsync(
          this.entityFqn,
          this.entityType,
          this.config,
          this.queryFilterString
        );
        toast.success("CSV 导出任务已提交");
      } catch (error) {
        toast.error(getErrorMessage(error, "CSV 导出失败"));
      }
    },
    async loadDataQualityLineage() {
      if (!this.entityFqn) {
        toast.info("数据质量血缘仅支持实体血缘");
        return;
      }
      // 数据质量血缘为 table 级语义（后端按 table 实体校验，服务/库级
      // FQN 404「table 不存在」——2026-11-21 挂账 ㊸）：非 table 实体
      // 前置拦截提示，不再打路由
      if (this.entityType && this.entityType !== "table") {
        toast.info("数据质量血缘仅支持表（table）级实体");
        return;
      }
      try {
        this.dataQualityLineage = await metadataClient.api.lineage.getDataQualityLineage(
          this.entityFqn,
          this.config,
          this.queryFilterString
        );
        await this.redrawLineage();
        toast.success("数据质量血缘已加载");
      } catch (error) {
        this.dataQualityLineage = undefined;
        toast.error(getErrorMessage(error, "数据质量血缘加载失败"));
      }
    },
    async loadDirectionalLineage(direction: LineageDirection, node: LineageNodeData, depth = 1) {
      if (this.isEditMode) {
        toast.info("编辑态下暂不支持展开血缘，请先保存或取消");
        return;
      }
      if (!node.fullyQualifiedName) {
        return;
      }
      try {
        const data = await metadataClient.api.lineage.getLineage({
          config: {
            ...this.config,
            downstreamDepth: direction === "downstream" ? depth : 0,
            upstreamDepth: direction === "upstream" ? depth : 0,
          },
          direction,
          entityType: String(node.entityType ?? node.type ?? ""),
          fqn: node.fullyQualifiedName,
          queryFilter: this.queryFilterString,
        });
        const merged = mergeLineageData(
          this.lineageData ?? rawDataFromGraph(this.rawNodes, this.rawEdges),
          data
        );
        await this.applyGraph(
          markNodeExpanded(merged, node.fullyQualifiedName, direction),
          this.graphRootFqn || this.entityFqn
        );
      } catch (error) {
        toast.error(getErrorMessage(error, "追加血缘节点失败"));
      }
    },
    async loadEntityLineage(entityType: string, fqn: string) {
      if (this.isEditMode) {
        toast.info("编辑态下暂不支持切换血缘，请先保存或取消");
        return;
      }
      this.loading = true;
      this.error = "";
      this.entityType = entityType;
      this.entityFqn = fqn;
      this.platformView = "None";
      this.dataQualityLineage = undefined;
      this.isDataObservabilityEnabled = false;
      try {
        const entityRequest = isMetadataAssetType(entityType)
          ? metadataClient.api.explore.getAssetDetail(entityType, fqn)
          : Promise.reject(new Error("当前实体类型暂无详情接口"));
        const [entityResult, lineageResult] = await Promise.allSettled([
          entityRequest,
          metadataClient.api.lineage.getLineage({
            config: this.config,
            entityType,
            fqn,
            queryFilter: this.queryFilterString,
          }),
        ]);
        this.entity =
          entityResult.status === "fulfilled"
            ? entityResult.value
            : {
                entityType,
                fullyQualifiedName: fqn,
                name: fqn.split(".").at(-1) ?? fqn,
                type: entityType,
              };

        if (lineageResult.status === "rejected") {
          throw lineageResult.reason;
        }

        await this.applyGraph(lineageResult.value, fqn);
      } catch (error) {
        this.error = getErrorMessage(error, "实体血缘加载失败");
        this.nodes = [];
        this.edges = [];
      } finally {
        this.loading = false;
      }
    },
    async loadEntityLineageByPlatformView(view: LineagePlatformView) {
      if (this.isEditMode) {
        toast.info("编辑态下暂不支持切换视图，请先保存或取消");
        return;
      }
      this.platformView = view;
      if (view !== "None") {
        this.isEditMode = false;
      }

      if (view === "None") {
        await this.loadEntityLineage(this.entityType, this.entityFqn);
        return;
      }

      if (!this.entity || !this.entityFqn || !this.entityType) {
        return;
      }

      const currentEntityType = String(
        this.entity.entityType ?? this.entity.type ?? this.entityType
      );
      const target =
        view === "Service"
          ? (this.entity.service ??
            (currentEntityType.includes("Service") || currentEntityType === "service"
              ? this.entity
              : undefined))
          : view === "Domain"
            ? (this.entity.domains?.[0] ??
              (currentEntityType === "domain" ? this.entity : undefined))
            : (this.entity.dataProducts?.[0] ??
              (currentEntityType === "dataProduct" ? this.entity : undefined));

      if (!target?.fullyQualifiedName || !target.type) {
        const labels: Record<Exclude<LineagePlatformView, "None">, string> = {
          DataProduct: "数据产品",
          Domain: "域",
          Service: "服务",
        };
        toast.info(`当前实体没有可切换的${labels[view]}`);
        this.platformView = "None";
        return;
      }

      this.loading = true;
      this.error = "";
      this.isColumnLineageEnabled = false;
      this.isDataObservabilityEnabled = false;
      try {
        const data = await metadataClient.api.lineage.getLineage({
          config: this.config,
          entityType: target.type,
          fqn: target.fullyQualifiedName,
          queryFilter: this.queryFilterString,
        });
        await this.applyGraph(data, target.fullyQualifiedName);
      } catch (error) {
        this.error = getErrorMessage(error, "关联视图血缘加载失败");
        this.nodes = [];
        this.edges = [];
      } finally {
        this.loading = false;
      }
    },
    async loadMoreLineage(node: LineageNodeData) {
      if (this.isEditMode) {
        toast.info("编辑态下暂不支持加载更多血缘，请先保存或取消");
        return false;
      }
      if (node.entityType !== "load_more" || !node.pagination_data || !node.direction) {
        return false;
      }

      const parentGraphNode = this.nodes.find((item) => item.id === node.pagination_data?.parentId);
      const parent = parentGraphNode?.data.entity;
      if (!parent?.fullyQualifiedName) {
        return false;
      }

      try {
        const data = await metadataClient.api.lineage.getLineage({
          config: {
            ...this.config,
            downstreamDepth: node.direction === "downstream" ? 1 : 0,
            upstreamDepth: node.direction === "upstream" ? 1 : 0,
          },
          direction: node.direction,
          entityType: String(parent.entityType ?? parent.type ?? ""),
          fqn: parent.fullyQualifiedName,
          from: node.pagination_data.index,
          queryFilter: this.queryFilterString,
        });
        const merged = mergeLineageData(
          this.lineageData ?? rawDataFromGraph(this.rawNodes, this.rawEdges),
          data
        );
        await this.applyGraph(merged, this.graphRootFqn || this.entityFqn);
        return true;
      } catch (error) {
        toast.error(getErrorMessage(error, "加载更多血缘节点失败"));
        return false;
      }
    },
    async loadPlatformLineage(view?: LineagePlatformView) {
      if (this.isEditMode) {
        toast.info("编辑态下暂不支持切换血缘视图，请先保存或取消");
        return;
      }
      const nextView = view && view !== "None" ? view : "Service";
      this.loading = true;
      this.error = "";
      this.entity = undefined;
      this.entityFqn = "";
      this.entityType = "";
      this.platformView = nextView;
      this.isColumnLineageEnabled = false;
      this.isDataObservabilityEnabled = false;
      this.dataQualityLineage = undefined;
      try {
        const data = await metadataClient.api.lineage.getPlatformLineage({
          config: this.config,
          queryFilter: this.queryFilterString,
          view: nextView,
        });
        await this.applyGraph(data);
      } catch (error) {
        this.error = getErrorMessage(error, "平台血缘加载失败");
        this.nodes = [];
        this.edges = [];
      } finally {
        this.loading = false;
      }
    },
    async redrawLineage() {
      if (this.isEditMode) {
        toast.info("编辑态下暂不支持重排血缘，请先保存或取消");
        return;
      }
      await this.applyGraph(
        this.lineageData ?? rawDataFromGraph(this.rawNodes, this.rawEdges),
        this.graphRootFqn || this.entityFqn || undefined
      );
    },
    async searchEntities(
      query: string,
      options: {
        page?: number;
        signal?: AbortSignal;
        size?: number;
        view?: LineagePlatformView;
      } = {}
    ) {
      const { page = 1, signal, size = 20, view = "None" } = options;
      const index =
        view === "Service"
          ? ["service"]
          : view === "Domain"
            ? ["domain"]
            : view === "DataProduct"
              ? ["dataAsset"]
              : ["dataAsset", "domain", "service"];
      const viewFilter: SearchQueryFilter | undefined =
        view === "DataProduct"
          ? {
              query: {
                bool: {
                  must: [{ term: { entityType: "dataProduct" } }],
                },
              },
            }
          : undefined;
      const response = await metadataClient.api.explore.search<MetadataAsset>(
        {
          deleted: false,
          index,
          page,
          query,
          queryFilter:
            view === "DataProduct" ? viewFilter : mergeQueryFilters(exclusionFilter(), viewFilter),
          size,
        },
        { signal }
      );

      return {
        items: response.hits.hits.map((hit) => hit._source),
        total: response.hits.total.value,
      };
    },
    selectEdge(edge?: LineageGraphEdge) {
      if (!canLeaveNodeEdit(this)) {
        return false;
      }
      this.selectedEdge = edge;
      this.selectedNode = undefined;
      this.edgeDrawerOpen = Boolean(edge);
      this.nodeEditDirty = false;
      this.traceEdges = edge ? new Set([edge.id]) : new Set();
      this.traceNodes = edge ? new Set([edge.source, edge.target]) : new Set();
      return true;
    },
    selectNode(node?: LineageGraphNode) {
      if (node?.id !== this.selectedNode?.id && !canLeaveNodeEdit(this)) {
        return false;
      }
      this.selectedNode = node;
      this.selectedEdge = undefined;
      this.edgeDrawerOpen = false;
      this.nodeEditDirty = false;
      if (!node) {
        this.traceNodes = new Set();
        this.traceEdges = new Set();
        return true;
      }

      const upstreamIds = connectedIds(node.id, this.edges, "upstream");
      const downstreamIds = connectedIds(node.id, this.edges, "downstream");
      this.traceNodes = new Set([node.id, ...upstreamIds, ...downstreamIds]);
      this.traceEdges = new Set(
        this.edges
          .filter((edge) => this.traceNodes.has(edge.source) && this.traceNodes.has(edge.target))
          .map((edge) => edge.id)
      );
      return true;
    },
    setNodeEditState(state: { dirty?: boolean; saving?: boolean }) {
      if (state.dirty !== undefined) {
        this.nodeEditDirty = state.dirty;
      }
      if (state.saving !== undefined) {
        this.nodeEditSaving = state.saving;
      }
    },
    setPlatformView(view: LineagePlatformView) {
      this.platformView = view;
      if (view !== "None") {
        this.isColumnLineageEnabled = false;
        this.isDataObservabilityEnabled = false;
      }
    },
    async toggleColumnLineage(enabled: boolean) {
      this.isColumnLineageEnabled = enabled;
      if (enabled) {
        if (this.platformView !== "None" && this.entityFqn && this.entityType) {
          await this.loadEntityLineage(this.entityType, this.entityFqn);
          this.isColumnLineageEnabled = true;
        } else {
          this.platformView = "None";
          await this.redrawLineage();
        }
        return;
      }
      await this.redrawLineage();
    },
    async toggleDataObservability(enabled: boolean) {
      this.isDataObservabilityEnabled = enabled;
      if (enabled) {
        if (this.platformView !== "None" && this.entityFqn && this.entityType) {
          await this.loadEntityLineage(this.entityType, this.entityFqn);
          this.isDataObservabilityEnabled = true;
        } else {
          this.platformView = "None";
        }
        await this.loadDataQualityLineage();
        return;
      }
      this.dataQualityLineage = undefined;
      await this.redrawLineage();
    },
    toggleEditMode() {
      if (this.platformView !== "None") {
        toast.info("关联视图不支持编辑血缘");
        this.isEditMode = false;
        return;
      }
      if (!this.entityFqn) {
        toast.info("平台血缘暂不支持编辑，请先选择具体实体");
        return;
      }
      if (this.isEditMode) {
        if (
          this.hasUnsavedLineageChanges &&
          !globalThis.confirm("有未保存的血缘变更，确定退出编辑吗？")
        ) {
          return;
        }
        this.isEditMode = false;
        this.resetLineageEditState();
        return;
      }
      this.resetLineageEditState();
      this.isEditMode = true;
    },
    openAddNodePanel() {
      if (!this.isEditMode) {
        return;
      }
      this.addNodePanelOpen = true;
    },
    closeAddNodePanel() {
      this.addNodePanelOpen = false;
    },
    addLineageNode(asset: MetadataAsset, position?: { x: number; y: number }) {
      if (!this.isEditMode) {
        return;
      }
      const id = asset.id || asset.fullyQualifiedName;
      if (!id) {
        toast.error("资产缺少标识，无法添加");
        return;
      }
      if (this.nodes.some((node) => node.id === id)) {
        toast.info("该实体已在血缘图中");
        return;
      }
      const entity: LineageNodeData = {
        ...asset,
        entityType: String(asset.entityType ?? asset.type ?? "entity"),
        id,
        paging: { entityDownstreamCount: 0, entityUpstreamCount: 0 },
      };
      const graphNode: LineageGraphNode = {
        data: {
          columnsHavingLineage: [],
          entity,
          hasIncomers: false,
          hasOutgoers: false,
          isDownstreamNode: false,
          isRootNode: false,
          isUpstreamNode: false,
          nodeId: id,
          paging: entity.paging,
        },
        id,
        position: position ?? { x: 0, y: 0 },
        type: "lineage",
      };
      this.nodes = [...this.nodes, graphNode];
      this.pendingNodeIds = new Set([...this.pendingNodeIds, id]);
    },
    connectLineageNodes(params: { source: string; target: string }) {
      if (!this.isEditMode) {
        return false;
      }
      const { source, target } = params;
      if (!source || !target || source === target) {
        toast.error("血缘边两端不能是同一实体");
        return false;
      }
      const sourceEntity = this.nodes.find((node) => node.id === source)?.data.entity;
      const targetEntity = this.nodes.find((node) => node.id === target)?.data.entity;
      const fromEntity = edgeEndpointRef(sourceEntity);
      const toEntity = edgeEndpointRef(targetEntity);
      if (!fromEntity || !toEntity) {
        toast.error("无法定位血缘边端点实体");
        return false;
      }
      if (
        this.edges.some(
          (edge) => isEntityEdge(edge) && edge.source === source && edge.target === target
        )
      ) {
        toast.info("该血缘边已存在，重复保存将幂等合并");
        return false;
      }
      const id = `${source}->${target}`;
      const edge: LineageGraphEdge = {
        data: {
          fromEntity,
          source: "Manual",
          toEntity,
        },
        id,
        source,
        style: { strokeWidth: 2 },
        target,
        type: "default",
      };
      this.edges = [...this.edges, edge];
      this.pendingEdgeIds = new Set([...this.pendingEdgeIds, id]);
      this.selectEdge(edge);
      return true;
    },
    updateLineageEdgeDetails(
      edgeId: string,
      patch: { description?: string; columnsLineage?: ColumnLineage[] }
    ) {
      if (!this.isEditMode) {
        return false;
      }
      const index = this.edges.findIndex((edge) => edge.id === edgeId);
      if (index < 0) {
        return false;
      }
      const edge = this.edges[index];
      if (isPipelineAuthoredEdge(edge)) {
        toast.info("管道归因边由采集管线维护，不支持编辑");
        return false;
      }
      const details: EdgeDetails = { ...edge.data };
      if (patch.description !== undefined) {
        details.description = patch.description;
      }
      if (patch.columnsLineage !== undefined) {
        details.columns = patch.columnsLineage;
      }
      const nextEdge: LineageGraphEdge = { ...edge, data: details };
      const edges = [...this.edges];
      edges[index] = nextEdge;
      this.edges = edges;
      if (!this.pendingEdgeIds.has(edgeId)) {
        this.editedEdgeKeys = new Set([...this.editedEdgeKeys, edgeId]);
      }
      this.selectedEdge = nextEdge;
      return true;
    },
    removeLineageEdge(edgeId: string) {
      if (!this.isEditMode) {
        return;
      }
      const edge = this.edges.find((item) => item.id === edgeId);
      if (!edge) {
        return;
      }
      if (isPipelineAuthoredEdge(edge)) {
        toast.info("管道归因边由采集管线维护，不支持删除");
        return;
      }
      if (this.pendingEdgeIds.has(edgeId)) {
        const pending = new Set(this.pendingEdgeIds);
        pending.delete(edgeId);
        this.pendingEdgeIds = pending;
      } else {
        const fromEntity = edgeEndpointRef(
          this.nodes.find((node) => node.id === edge.source)?.data.entity
        );
        const toEntity = edgeEndpointRef(
          this.nodes.find((node) => node.id === edge.target)?.data.entity
        );
        if (!fromEntity || !toEntity) {
          toast.error("无法定位血缘边端点实体");
          return;
        }
        this.deletedEdgeRefs = [...this.deletedEdgeRefs, { fromEntity, toEntity }];
        this.editedEdgeKeys = new Set([...this.editedEdgeKeys].filter((key) => key !== edgeId));
      }
      this.edges = this.edges.filter((item) => item.id !== edgeId);
      if (this.selectedEdge?.id === edgeId) {
        this.clearSelection(true);
      }
    },
    resetLineageEditState() {
      this.addNodePanelOpen = false;
      this.deletedEdgeRefs = [];
      this.editedEdgeKeys = new Set();
      this.pendingEdgeIds = new Set();
      this.pendingNodeIds = new Set();
      this.savingLineage = false;
    },
    async saveLineageChanges() {
      if (!this.isEditMode || this.savingLineage) {
        return false;
      }
      if (!this.hasUnsavedLineageChanges) {
        toast.info("没有需要保存的血缘变更");
        this.isEditMode = false;
        this.resetLineageEditState();
        return true;
      }
      this.savingLineage = true;
      const failures: string[] = [];
      try {
        for (const ref of this.deletedEdgeRefs) {
          try {
            await metadataClient.api.lineage.deleteLineageEdge({
              fromId: ref.fromEntity.id ?? "",
              fromType: ref.fromEntity.type ?? "entity",
              toId: ref.toEntity.id ?? "",
              toType: ref.toEntity.type ?? "entity",
            });
          } catch (error) {
            failures.push(
              `删除 ${edgeEndpointLabel(ref.fromEntity)} → ${edgeEndpointLabel(ref.toEntity)}：${getErrorMessage(error, "未知错误")}`
            );
          }
        }
        for (const edge of this.edges) {
          if (
            !isEntityEdge(edge) ||
            (!this.pendingEdgeIds.has(edge.id) && !this.editedEdgeKeys.has(edge.id))
          ) {
            continue;
          }
          const fromEntity = edgeEndpointRef(
            this.nodes.find((node) => node.id === edge.source)?.data.entity
          );
          const toEntity = edgeEndpointRef(
            this.nodes.find((node) => node.id === edge.target)?.data.entity
          );
          if (!fromEntity || !toEntity) {
            failures.push(`保存 ${edge.id}：无法定位端点实体`);
            continue;
          }
          try {
            await metadataClient.api.lineage.updateLineageEdge({
              edge: {
                fromEntity,
                lineageDetails: {
                  columnsLineage: edge.data.columns?.length ? edge.data.columns : undefined,
                  description: edge.data.description || undefined,
                  source: edge.data.source ?? "Manual",
                },
                toEntity,
              },
            });
          } catch (error) {
            failures.push(
              `保存 ${edgeEndpointLabel(fromEntity)} → ${edgeEndpointLabel(toEntity)}：${getErrorMessage(error, "未知错误")}`
            );
          }
        }
      } finally {
        this.savingLineage = false;
      }
      if (failures.length > 0) {
        toast.error(`有 ${failures.length} 条血缘变更保存失败：${failures[0]}`);
        return false;
      }
      toast.success("血缘变更已保存");
      this.isEditMode = false;
      this.resetLineageEditState();
      await this.loadEntityLineage(this.entityType, this.entityFqn);
      return true;
    },
    async cancelLineageEditing() {
      if (!this.isEditMode) {
        return;
      }
      if (
        this.hasUnsavedLineageChanges &&
        !globalThis.confirm("有未保存的血缘变更，确定放弃吗？")
      ) {
        return;
      }
      this.isEditMode = false;
      this.resetLineageEditState();
      if (this.entityType && this.entityFqn) {
        await this.loadEntityLineage(this.entityType, this.entityFqn);
        return;
      }
      await this.redrawLineage();
    },
    updateConfig(config: LineageConfig) {
      this.config = config;
    },
    updatePersistedNodeEntity(saved: MetadataAsset) {
      this.nodes = this.nodes.map((node) =>
        isSameEntity(node.data.entity, saved)
          ? {
              ...node,
              data: {
                ...node.data,
                entity: mergePersistedEntity(node.data.entity, saved),
              },
            }
          : node
      );
      this.rawNodes = this.rawNodes.map((node) =>
        isSameEntity(node, saved) ? mergePersistedEntity(node, saved) : node
      );
      this.lineageData = updateLineageDataEntity(this.lineageData, saved);
      this.dataQualityLineage = updateLineageDataEntity(this.dataQualityLineage, saved);
      if (this.entity && isSameEntity(this.entity, saved)) {
        this.entity = mergePersistedEntity(this.entity, saved);
      }
      this.selectedNode = this.selectedNode
        ? this.nodes.find((node) => node.id === this.selectedNode?.id)
        : undefined;
      this.nodeEditDirty = false;
    },
    updateQuickFilters(filter?: SearchQueryFilter) {
      this.quickFilters = filter;
    },
    async fetchFkCandidates(service?: string) {
      this.fkCandidatesLoading = true;
      try {
        this.fkCandidates = await metadataClient.api.lineage.getFkCandidates(service);
      } catch (error) {
        this.fkCandidates = undefined;
        toast.error(getErrorMessage(error, "外键候选加载失败"));
      } finally {
        this.fkCandidatesLoading = false;
      }
    },
    async confirmFkCandidates(candidates: FkConfirmPayload[]): Promise<FkConfirmResponse | null> {
      if (candidates.length === 0) {
        return null;
      }
      this.fkConfirming = true;
      try {
        return await metadataClient.api.lineage.confirmFkCandidates(candidates);
      } catch (error) {
        toast.error(getErrorMessage(error, "外键候选确认失败"));
        return null;
      } finally {
        this.fkConfirming = false;
      }
    },
    async removeFkEdges(service?: string): Promise<number> {
      this.fkConfirming = true;
      try {
        const result = await metadataClient.api.lineage.removeFkEdges(service);
        return result.removed;
      } catch (error) {
        toast.error(getErrorMessage(error, "外键派生边清理失败"));
        return 0;
      } finally {
        this.fkConfirming = false;
      }
    },
  },
  getters: {
    hasUnsavedLineageChanges(state) {
      return (
        state.deletedEdgeRefs.length > 0 ||
        state.editedEdgeKeys.size > 0 ||
        state.pendingEdgeIds.size > 0 ||
        state.pendingNodeIds.size > 0
      );
    },
    queryFilterString(state) {
      const filter = mergeQueryFilters(state.quickFilters, undefined);
      return filter ? JSON.stringify(filter) : undefined;
    },
  },
  state: (): LineageState => ({
    addNodePanelOpen: false,
    config: { ...DEFAULT_CONFIG },
    dataQualityLineage: undefined,
    deletedEdgeRefs: [],
    editedEdgeKeys: new Set(),
    edgeDrawerOpen: false,
    edges: [],
    entity: undefined,
    entityFqn: "",
    entityType: "",
    error: "",
    fkCandidates: undefined,
    fkCandidatesLoading: false,
    fkConfirming: false,
    graphRootFqn: "",
    isColumnLineageEnabled: false,
    isDataObservabilityEnabled: false,
    isEditMode: false,
    lineageData: undefined,
    loading: false,
    nodeEditDirty: false,
    nodeEditSaving: false,
    nodes: [],
    pendingEdgeIds: new Set(),
    pendingNodeIds: new Set(),
    platformView: "None",
    quickFilters: undefined,
    rawEdges: [],
    rawNodes: [],
    savingLineage: false,
    selectedEdge: undefined,
    selectedNode: undefined,
    traceEdges: new Set(),
    traceNodes: new Set(),
  }),
});
