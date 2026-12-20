import ELKGraph, {
  type ElkExtendedEdge,
  type ElkNode,
  type LayoutOptions,
} from "elkjs/lib/elk.bundled.js";

import type {
  EdgeDetails,
  LineageChildData,
  LineageData,
  LineageDirection,
  LineageGraphEdge,
  LineageGraphNode,
  LineageNodeData,
  TempLineageTable,
} from "@/ontology/api/om";

export const LINEAGE_NODE_WIDTH = 400;
export const LINEAGE_NODE_HEIGHT = 66;
const LOAD_MORE_NODE_WIDTH = 180;
const LOAD_MORE_NODE_HEIGHT = 40;
const FALLBACK_LAYER_GAP = 600;
const FALLBACK_NODE_GAP = 80;
const elk = new ELKGraph();
const elkLayoutOptions: LayoutOptions = {
  "elk.algorithm": "layered",
  "elk.direction": "RIGHT",
  "elk.layered.nodePlacement.strategy": "SIMPLE",
  "elk.layered.spacing.nodeNodeBetweenLayers": "200",
  "elk.partitioning.activate": "true",
  "elk.spacing.nodeNode": "80",
};

interface LineageGraphOptions {
  columnLineageEnabled?: boolean;
  dataQualityLineage?: LineageData;
}

export function nodeId(entity: LineageNodeData): string {
  return entity.id || entity.fullyQualifiedName || entity.name;
}

function endpointKeys(endpoint: EdgeDetails["fromEntity"]): string[] {
  if (typeof endpoint === "string") {
    return [endpoint].filter(Boolean);
  }

  return [endpoint.id, endpoint.fullyQualifiedName, endpoint.fqnHash].filter(
    (value): value is string => Boolean(value)
  );
}

function endpointMatches(endpoint: EdgeDetails["fromEntity"], entity: LineageNodeData) {
  const keys = new Set(endpointKeys(endpoint));
  return [entity.id, entity.fullyQualifiedName, entity.name, entity.lineageKey].some((key) =>
    key ? keys.has(key) : false
  );
}

function endpointRef(entity: LineageNodeData): EdgeDetails["fromEntity"] {
  return {
    fullyQualifiedName: entity.fullyQualifiedName,
    id: nodeId(entity),
    type: String(entity.entityType ?? entity.type ?? "entity"),
  };
}

function endpointPrimary(endpoint: EdgeDetails["fromEntity"]) {
  return endpointKeys(endpoint)[0] ?? "";
}

function edgeId(edge: EdgeDetails, source?: string, target?: string): string {
  const resolvedSource = source || endpointPrimary(edge.fromEntity);
  const resolvedTarget = target || endpointPrimary(edge.toEntity);
  const columnKey = edge.columns
    ?.map((column) => `${column.fromColumn ?? column.fromColumns?.join(",")}:${column.toColumn}`)
    .join("|");

  return [resolvedSource, resolvedTarget, columnKey].filter(Boolean).join("->");
}

function columnKey(value?: string) {
  return value?.trim() ?? "";
}

function uniqueEdges(edges: EdgeDetails[]): EdgeDetails[] {
  const seen = new Set<string>();
  return edges.filter((edge) => {
    const id = edgeId(edge);
    if (!id || seen.has(id)) {
      return false;
    }
    seen.add(id);
    return true;
  });
}

function collectNodes(data: LineageData, rootFqn?: string): LineageNodeData[] {
  const nodes = Object.entries(data.nodes ?? {}).map(([key, node]) => {
    const lineageNode =
      node && typeof node === "object" && "entity" in node
        ? node
        : { entity: node as LineageNodeData };
    const entity = lineageNode.entity;
    const nodeKey = key === String(Number(key)) ? undefined : key;

    return {
      ...entity,
      downstreamExpandPerformed:
        entity.downstreamExpandPerformed ?? entity.fullyQualifiedName === rootFqn,
      id: entity.id ?? nodeKey,
      lineageKey: nodeKey,
      nodeDepth: entity.nodeDepth ?? lineageNode.nodeDepth,
      paging: {
        entityDownstreamCount:
          entity.paging?.entityDownstreamCount ?? lineageNode.paging?.entityDownstreamCount ?? 0,
        entityUpstreamCount:
          entity.paging?.entityUpstreamCount ?? lineageNode.paging?.entityUpstreamCount ?? 0,
      },
      upstreamExpandPerformed:
        entity.upstreamExpandPerformed ?? entity.fullyQualifiedName === rootFqn,
    };
  });
  const nodeMap = new Map<string, LineageNodeData>();

  nodes.forEach((node) => {
    const id = nodeId(node);
    if (id) {
      nodeMap.set(id, node);
    }
  });

  return Array.from(nodeMap.values());
}

/** OM 2.0.7 线格式边 {fromEntity,toEntity,lineageDetails} → 前端扁平 EdgeDetails（列键 columnsLineage→columns） */
function unwrapLineageDetails(edge: EdgeDetails): EdgeDetails {
  const details = edge.lineageDetails;
  if (!details) {
    return edge;
  }
  const { columnsLineage, ...flat } = details;
  return {
    ...flat,
    ...edge,
    columns: edge.columns ?? columnsLineage,
    source: edge.source ?? flat.source,
  };
}

function collectEdges(data: LineageData): EdgeDetails[] {
  const lineageEdges = [
    ...Object.values(data.downstreamEdges ?? {}),
    ...Object.values(data.upstreamEdges ?? {}),
  ];
  return uniqueEdges(
    (lineageEdges.length ? lineageEdges : Object.values(data.edges ?? {})).map(unwrapLineageDetails)
  );
}

function processPipelineEdge(edge: EdgeDetails, pipelineNode: LineageNodeData): EdgeDetails[] {
  const pipelineRef = endpointRef({
    ...pipelineNode,
    entityType:
      pipelineNode.entityType ??
      pipelineNode.type ??
      edge.pipelineEntityType ??
      edge.pipeline?.type ??
      "pipeline",
  });

  return [
    { extraInfo: edge, fromEntity: edge.fromEntity, toEntity: pipelineRef },
    { extraInfo: edge, fromEntity: pipelineRef, toEntity: edge.toEntity },
  ];
}

function processPipelineEdges(edges: EdgeDetails[], nodes: LineageNodeData[]) {
  return edges.flatMap((edge) => {
    if (!edge.pipeline?.fullyQualifiedName && !edge.pipeline?.id) {
      return [edge];
    }

    const pipelineNode = nodes.find(
      (node) =>
        node.fullyQualifiedName === edge.pipeline?.fullyQualifiedName ||
        node.id === edge.pipeline?.id
    );

    return pipelineNode ? processPipelineEdge(edge, pipelineNode) : [edge];
  });
}

function createLoadMoreNode(
  parentNode: LineageNodeData,
  currentCount: number,
  totalCount: number,
  direction: LineageDirection
): LineageNodeData {
  const parentId = nodeId(parentNode);
  const id = `loadmore_${direction}_${parentId}`;

  return {
    direction,
    displayName: "Load More",
    entityType: "load_more",
    fullyQualifiedName: id,
    id,
    name: id,
    pagination_data: {
      childrenLength: Math.max(totalCount - currentCount, 0),
      index: currentCount,
      parentId,
    },
    type: "load_more",
  };
}

function createLoadMoreEdge(
  parentNode: LineageNodeData,
  loadMoreNode: LineageNodeData,
  isDownstream: boolean
): EdgeDetails {
  const [source, target] = isDownstream ? [parentNode, loadMoreNode] : [loadMoreNode, parentNode];

  return {
    fromEntity: endpointRef(source),
    toEntity: endpointRef(target),
  };
}

function handleNodePagination(
  node: LineageNodeData,
  edges: EdgeDetails[] | Record<string, EdgeDetails> | undefined,
  isDownstream: boolean
) {
  const totalCount = isDownstream
    ? node.paging?.entityDownstreamCount
    : node.paging?.entityUpstreamCount;

  if (!totalCount || totalCount <= 0) {
    return {};
  }

  const currentCount = Object.values(edges ?? {}).filter((edge) =>
    isDownstream ? endpointMatches(edge.fromEntity, node) : endpointMatches(edge.toEntity, node)
  ).length;

  if (currentCount >= totalCount) {
    return {};
  }

  const loadMoreNode = createLoadMoreNode(
    node,
    currentCount,
    totalCount,
    isDownstream ? "downstream" : "upstream"
  );
  const loadMoreEdge = createLoadMoreEdge(node, loadMoreNode, isDownstream);

  return { newEdge: loadMoreEdge, newNode: loadMoreNode };
}

function processPagination(
  nodes: LineageNodeData[],
  downstreamEdges?: EdgeDetails[] | Record<string, EdgeDetails>,
  upstreamEdges?: EdgeDetails[] | Record<string, EdgeDetails>
) {
  const newNodes: LineageNodeData[] = [];
  const newEdges: EdgeDetails[] = [];

  nodes
    .filter((node) => {
      const type = String(node.entityType ?? node.type ?? "");
      return type !== "pipeline" && type !== "storedProcedure";
    })
    .forEach((node) => {
      const downstream = handleNodePagination(node, downstreamEdges, true);
      if (downstream.newNode && downstream.newEdge) {
        newNodes.push(downstream.newNode);
        newEdges.push(downstream.newEdge);
      }

      const upstream = handleNodePagination(node, upstreamEdges, false);
      if (upstream.newNode && upstream.newEdge) {
        newNodes.push(upstream.newNode);
        newEdges.push(upstream.newEdge);
      }
    });

  return { newEdges, newNodes };
}

function asTempLineageTables(value: unknown[] | undefined): TempLineageTable[] {
  return (value ?? []).filter((item): item is TempLineageTable => {
    if (!item || typeof item !== "object") {
      return false;
    }

    return "fromEntity" in item || "toEntity" in item;
  });
}

function getOrCreateTempNode(
  nameOrFqn: string,
  existingByFqn: Map<string, LineageNodeData>,
  newTempNodes: Map<string, LineageNodeData>
): LineageNodeData {
  const existing = existingByFqn.get(nameOrFqn);
  if (existing) {
    return existing;
  }

  const current = newTempNodes.get(nameOrFqn);
  if (current) {
    return current;
  }

  const tempNode: LineageNodeData = {
    displayName: nameOrFqn,
    entityType: "table",
    fullyQualifiedName: nameOrFqn,
    id: `temp_${nameOrFqn}`,
    isTempTable: true,
    name: nameOrFqn,
    type: "table",
  };
  newTempNodes.set(nameOrFqn, tempNode);
  return tempNode;
}

function extractTempLineageNodes(edges: EdgeDetails[], existingNodes: LineageNodeData[]) {
  const newTempNodes = new Map<string, LineageNodeData>();
  const newEdges: EdgeDetails[] = [];
  const existingByFqn = new Map(
    existingNodes
      .filter((node) => Boolean(node.fullyQualifiedName))
      .map((node) => [node.fullyQualifiedName as string, node])
  );

  edges.forEach((edge) => {
    asTempLineageTables(edge.tempLineageTables).forEach((hop) => {
      if (!hop.fromEntity || !hop.toEntity) {
        return;
      }
      const fromNode = getOrCreateTempNode(hop.fromEntity, existingByFqn, newTempNodes);
      const toNode = getOrCreateTempNode(hop.toEntity, existingByFqn, newTempNodes);
      newEdges.push({
        fromEntity: endpointRef(fromNode),
        toEntity: endpointRef(toNode),
      });
    });
  });

  const nodes = Array.from(newTempNodes.values()).filter(
    (node) => !existingByFqn.has(node.fullyQualifiedName ?? "")
  );

  return { edges: newEdges, nodes };
}

function preprocessLineageData(data: LineageData, rootFqn?: string, pipelineViewMode = "node") {
  const nodes = collectNodes(data, rootFqn);
  const allEdges = collectEdges(data);
  const processedEdges =
    pipelineViewMode === "node" ? processPipelineEdges(allEdges, nodes) : allEdges;
  const pagination = processPagination(nodes, data.downstreamEdges, data.upstreamEdges);
  const finalNodes = [...nodes, ...pagination.newNodes];
  const finalEdges = [...processedEdges, ...pagination.newEdges];
  const tempLineage = extractTempLineageNodes(finalEdges, finalNodes);
  const baseEdges = tempLineage.edges.length
    ? finalEdges.filter((edge) => !edge.tempLineageTables?.length)
    : finalEdges;

  return {
    edges: uniqueEdges([...baseEdges, ...tempLineage.edges]),
    nodes: [...finalNodes, ...tempLineage.nodes],
  };
}

function buildDepthMap(nodes: LineageNodeData[], edges: ResolvedLineageEdge[]) {
  const ids = new Set(nodes.map(nodeId));
  const outgoing = new Map<string, string[]>();
  const incoming = new Map<string, string[]>();

  edges.forEach((edge) => {
    const source = edge.source;
    const target = edge.target;
    if (!ids.has(source) || !ids.has(target)) {
      return;
    }
    outgoing.set(source, [...(outgoing.get(source) ?? []), target]);
    incoming.set(target, [...(incoming.get(target) ?? []), source]);
  });

  const depth = new Map<string, number>();
  nodes.forEach((node) => {
    if (typeof node.nodeDepth === "number") {
      depth.set(nodeId(node), node.nodeDepth);
    }
  });

  return { depth, incoming, outgoing };
}

interface ResolvedLineageEdge {
  details: EdgeDetails;
  id: string;
  source: string;
  target: string;
}

function resolveEdges(nodes: LineageNodeData[], edges: EdgeDetails[]): ResolvedLineageEdge[] {
  const idLookup = new Map<string, string>();
  nodes.forEach((node) => {
    const id = nodeId(node);
    [node.id, node.fullyQualifiedName, node.name, node.displayName, node.lineageKey]
      .filter(Boolean)
      .forEach((key) => {
        idLookup.set(String(key), id);
      });
  });

  return edges
    .map((edge) => {
      const source = endpointKeys(edge.fromEntity)
        .map((key) => idLookup.get(key))
        .find(Boolean);
      const target = endpointKeys(edge.toEntity)
        .map((key) => idLookup.get(key))
        .find(Boolean);

      if (!source || !target) {
        return undefined;
      }

      return {
        details: edge,
        id: edgeId(edge, source, target),
        source,
        target,
      };
    })
    .filter((edge): edge is ResolvedLineageEdge => Boolean(edge));
}

function createGraphEdge(edge: ResolvedLineageEdge): LineageGraphEdge {
  return {
    animated: Boolean(edge.details.pipeline ?? edge.details.extraInfo?.pipeline),
    data: edge.details,
    id: edge.id,
    source: edge.source,
    style: {
      strokeWidth: edge.details.columns?.length ? 2.5 : 2,
    },
    target: edge.target,
    type: edge.source === edge.target ? "self-loop" : "default",
  };
}

function createColumnGraphEdges(edges: ResolvedLineageEdge[]): LineageGraphEdge[] {
  const seen = new Set<string>();
  const columnEdges: LineageGraphEdge[] = [];

  edges.forEach((edge) => {
    edge.details.columns?.forEach((lineage) => {
      const fromColumns = lineage.fromColumns?.length
        ? lineage.fromColumns
        : lineage.fromColumn
          ? [lineage.fromColumn]
          : [];
      const targetColumn = columnKey(lineage.toColumn);
      if (!targetColumn || fromColumns.length === 0) {
        return;
      }

      fromColumns.forEach((fromColumn) => {
        const sourceColumn = columnKey(fromColumn);
        if (!sourceColumn) {
          return;
        }
        const id = `column-${sourceColumn}-${targetColumn}-${edge.source}-${edge.target}`;
        if (seen.has(id)) {
          return;
        }
        seen.add(id);
        columnEdges.push({
          animated: false,
          data: {
            ...edge.details,
            columns: [{ fromColumns: [sourceColumn], toColumn: targetColumn }],
          },
          id,
          source: edge.source,
          sourceHandle: sourceColumn,
          style: {
            stroke: "var(--primary)",
            strokeDasharray: "4 3",
            strokeWidth: 2,
          },
          target: edge.target,
          targetHandle: targetColumn,
          type: edge.source === edge.target ? "self-loop" : "default",
        });
      });
    });
  });

  return columnEdges;
}

function createColumnsHavingLineage(edges: ResolvedLineageEdge[]) {
  const columns = new Map<string, Set<string>>();
  edges.forEach((edge) => {
    edge.details.columns?.forEach((lineage) => {
      const fromColumns = lineage.fromColumns?.length
        ? lineage.fromColumns
        : lineage.fromColumn
          ? [lineage.fromColumn]
          : [];
      if (!columns.has(edge.source)) {
        columns.set(edge.source, new Set());
      }
      if (!columns.has(edge.target)) {
        columns.set(edge.target, new Set());
      }
      fromColumns
        .map(columnKey)
        .filter(Boolean)
        .forEach((column) => {
          columns.get(edge.source)?.add(column);
        });
      const targetColumn = columnKey(lineage.toColumn);
      if (targetColumn) {
        columns.get(edge.target)?.add(targetColumn);
      }
    });
  });

  return columns;
}

function createDataQualityNodeIds(dataQualityLineage: LineageData | undefined) {
  return new Set(collectNodes(dataQualityLineage ?? {}).map(nodeId));
}

function traceFromRoot(rootId: string | undefined, map: Map<string, string[]>): Set<string> {
  const visited = new Set<string>();
  if (!rootId) {
    return visited;
  }

  const queue = [rootId];
  while (queue.length > 0) {
    const current = queue.shift();
    if (!current) {
      continue;
    }
    map.get(current)?.forEach((next) => {
      if (!visited.has(next)) {
        visited.add(next);
        queue.push(next);
      }
    });
  }

  return visited;
}

function createGraphNode(
  node: LineageNodeData,
  meta: {
    columnsHavingLineage: Map<string, Set<string>>;
    columnLineageEnabled?: boolean;
    dataQualityNodeIds: Set<string>;
    depth: Map<string, number>;
    incoming: Map<string, string[]>;
    outgoing: Map<string, string[]>;
    rootFqn?: string;
    upstreamIds: Set<string>;
    downstreamIds: Set<string>;
  }
): LineageGraphNode {
  const id = nodeId(node);
  return {
    data: {
      columnsHavingLineage: Array.from(meta.columnsHavingLineage.get(id) ?? []),
      entity: node,
      hasIncomers: meta.incoming.has(id),
      hasOutgoers: meta.outgoing.has(id),
      isColumnLineageEnabled: meta.columnLineageEnabled,
      isDataQualityNode: meta.dataQualityNodeIds.has(id),
      isDownstreamNode: meta.downstreamIds.has(id),
      isRootNode: Boolean(meta.rootFqn && node.fullyQualifiedName === meta.rootFqn),
      isUpstreamNode: meta.upstreamIds.has(id),
      nodeDepth: meta.depth.get(id),
      nodeId: id,
      paging: node.paging,
    },
    id,
    position: { x: 0, y: 0 },
    type: "lineage",
  };
}

function estimatedNodeHeight(
  node: LineageNodeData,
  meta: {
    columnsHavingLineage: Map<string, Set<string>>;
    columnLineageEnabled?: boolean;
    rootFqn?: string;
    upstreamIds: Set<string>;
    downstreamIds: Set<string>;
  }
) {
  const id = nodeId(node);
  if (String(node.entityType ?? node.type ?? "") === "load_more") {
    return LOAD_MORE_NODE_HEIGHT;
  }
  const isExpandedNode =
    Boolean(meta.rootFqn && node.fullyQualifiedName === meta.rootFqn) ||
    meta.upstreamIds.has(id) ||
    meta.downstreamIds.has(id);
  if (!isExpandedNode) {
    return 62;
  }

  if (!meta.columnLineageEnabled) {
    return LINEAGE_NODE_HEIGHT;
  }

  const columnsWithLineage = meta.columnsHavingLineage.get(id);
  const childrenCount = columnsWithLineage?.size
    ? Math.min(columnsWithLineage.size, 8)
    : Math.min(getLineageChildren(node).length, 8);

  return LINEAGE_NODE_HEIGHT + 48 + childrenCount * 30;
}

function fallbackLayout(nodes: LineageGraphNode[], edges: LineageGraphEdge[]) {
  const ids = new Set(nodes.map((node) => node.id));
  const incoming = new Map<string, string[]>();
  const outgoing = new Map<string, string[]>();
  edges.forEach((edge) => {
    if (!ids.has(edge.source) || !ids.has(edge.target)) {
      return;
    }
    outgoing.set(edge.source, [...(outgoing.get(edge.source) ?? []), edge.target]);
    incoming.set(edge.target, [...(incoming.get(edge.target) ?? []), edge.source]);
  });

  const depth = new Map<string, number>();
  nodes.forEach((node) => {
    if (typeof node.data.entity.nodeDepth === "number") {
      depth.set(node.id, node.data.entity.nodeDepth);
      return;
    }
    if (incoming.has(node.id) && !outgoing.has(node.id)) {
      depth.set(node.id, 1);
      return;
    }
    if (!incoming.has(node.id) && outgoing.has(node.id)) {
      depth.set(node.id, -1);
      return;
    }
    depth.set(node.id, 0);
  });

  const layers = new Map<number, LineageGraphNode[]>();
  nodes.forEach((node) => {
    const layer = depth.get(node.id) ?? 0;
    layers.set(layer, [...(layers.get(layer) ?? []), node]);
  });
  const minLayer = Math.min(0, ...layers.keys());

  return Array.from(layers.keys())
    .sort((left, right) => left - right)
    .flatMap((layer) => {
      const layerNodes = layers.get(layer) ?? [];
      const offsetY = -((layerNodes.length - 1) * (LINEAGE_NODE_HEIGHT + FALLBACK_NODE_GAP)) / 2;
      return layerNodes.map((node, index) => ({
        ...node,
        position: {
          x: (layer - minLayer) * FALLBACK_LAYER_GAP,
          y: offsetY + index * (LINEAGE_NODE_HEIGHT + FALLBACK_NODE_GAP),
        },
      }));
    });
}

async function positionNodesUsingElk(
  nodes: LineageGraphNode[],
  edges: LineageGraphEdge[],
  meta: {
    columnsHavingLineage: Map<string, Set<string>>;
    columnLineageEnabled?: boolean;
    rootFqn?: string;
    upstreamIds: Set<string>;
    downstreamIds: Set<string>;
  }
) {
  const elkNodes: ElkNode[] = nodes.map((node) => ({
    height: estimatedNodeHeight(node.data.entity, meta),
    id: node.id,
    width:
      String(node.data.entity.entityType ?? node.data.entity.type ?? "") === "load_more"
        ? LOAD_MORE_NODE_WIDTH
        : LINEAGE_NODE_WIDTH,
    ...(typeof node.data.entity.nodeDepth === "number" && {
      layoutOptions: {
        "elk.partitioning.partition": String(node.data.entity.nodeDepth),
      },
    }),
  }));
  const elkEdges: ElkExtendedEdge[] = edges
    .filter((edge) => !edge.id.startsWith("column-"))
    .map((edge) => ({
      id: edge.id,
      sources: [edge.source],
      targets: [edge.target],
    }));

  try {
    const graph = await elk.layout({
      children: elkNodes,
      edges: elkEdges,
      id: "root",
      layoutOptions: elkLayoutOptions,
    });
    const layoutedNodes = new Map((graph.children ?? []).map((node) => [node.id, node]));

    return nodes.map((node) => {
      const layoutedNode = layoutedNodes.get(node.id);
      return {
        ...node,
        position: {
          x: layoutedNode?.x ?? 0,
          y: layoutedNode?.y ?? 0,
        },
      };
    });
  } catch {
    return fallbackLayout(nodes, edges);
  }
}

export async function toLineageGraph(
  data: LineageData,
  rootFqn?: string,
  pipelineViewMode = "node",
  options: LineageGraphOptions = {}
) {
  const { edges: rawEdges, nodes: rawNodes } = preprocessLineageData(
    data,
    rootFqn,
    pipelineViewMode
  );
  const edges = resolveEdges(rawNodes, rawEdges);
  const { depth, incoming, outgoing } = buildDepthMap(rawNodes, edges);
  const columnsHavingLineage = createColumnsHavingLineage(edges);
  const dataQualityNodeIds = createDataQualityNodeIds(options.dataQualityLineage);
  const rootId = rootFqn ? rawNodes.find((node) => node.fullyQualifiedName === rootFqn) : undefined;
  const upstreamIds = traceFromRoot(rootId ? nodeId(rootId) : undefined, incoming);
  const downstreamIds = traceFromRoot(rootId ? nodeId(rootId) : undefined, outgoing);

  const graphMeta = {
    columnLineageEnabled: options.columnLineageEnabled,
    columnsHavingLineage,
    dataQualityNodeIds,
    depth,
    downstreamIds,
    incoming,
    outgoing,
    rootFqn,
    upstreamIds,
  };

  const graphEdges: LineageGraphEdge[] = [
    ...edges.map(createGraphEdge),
    ...(options.columnLineageEnabled ? createColumnGraphEdges(edges) : []),
  ];
  const graphNodes = rawNodes
    .slice()
    .sort((left, right) =>
      (left.displayName || left.name || "").localeCompare(right.displayName || right.name || "")
    )
    .map((node) => createGraphNode(node, graphMeta));
  const layoutedNodes = await positionNodesUsingElk(graphNodes, graphEdges, graphMeta);

  return {
    edges: graphEdges,
    nodes: layoutedNodes,
    rawEdges: edges.map((edge) => edge.details),
    rawNodes,
  };
}

export function getLineageChildren(entity?: LineageNodeData): LineageChildData[] {
  const schemaFields = (value: unknown): LineageChildData[] | undefined =>
    value && typeof value === "object" && "schemaFields" in value
      ? ((value as { schemaFields?: LineageChildData[] }).schemaFields ?? [])
      : undefined;
  const children = ((entity?.flattenChildren as LineageChildData[] | undefined) ??
    entity?.columns ??
    (entity?.charts as LineageChildData[] | undefined) ??
    entity?.mlFeatures ??
    entity?.fields ??
    schemaFields(entity?.messageSchema) ??
    schemaFields(entity?.responseSchema) ??
    schemaFields(entity?.requestSchema) ??
    []) as LineageChildData[];

  return children.slice(0, 100);
}

export function displayEntityName(entity?: LineageNodeData) {
  return entity?.displayName || entity?.name || entity?.fullyQualifiedName || "未命名实体";
}
