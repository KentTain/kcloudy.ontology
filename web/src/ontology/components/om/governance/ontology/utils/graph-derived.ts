import type { Glossary, GlossaryTermRelationType } from "@/ontology/api/om";
import {
  ASSET_NODE_TYPE,
  ASSET_RELATION_TYPE,
  GLOSSARY_COLORS,
  METRIC_NODE_TYPE,
  RELATION_COLORS,
  withoutOntologyAutocompleteAll,
} from "../constants";
import type {
  ExplorationMode,
  GraphFilters,
  GraphSettings,
  HierarchyGraphResult,
  OntologyDataSource,
  OntologyGraphData,
  OntologyStats,
} from "../types";
import { isTermNode } from "./graph-builders";
import {
  computeGraphSearchHighlight,
  type GraphSearchHighlightInput,
  ontologyEdgeKey,
} from "./graph-search-highlight";
import { buildHierarchyGraphs } from "./hierarchy-graph-builder";

export interface DerivedOntologyGraph {
  filteredGraphData: OntologyGraphData | null;
  glossaryColorMap: Record<string, string>;
  graphDataToShow: OntologyGraphData | null;
  graphSearchHighlight: GraphSearchHighlightInput | null;
  hierarchyGraphData: HierarchyGraphResult | null;
  isHierarchyView: boolean;
  stats: OntologyStats | null;
}

export function deriveOntologyGraph({
  assetGraphData,
  dataSource,
  explorationMode,
  filters,
  glossaries,
  graphData,
  loadingTermIds,
  relationTypes,
  settings: _settings,
  termAssetCounts,
}: {
  assetGraphData: OntologyGraphData | null;
  dataSource: OntologyDataSource;
  explorationMode: ExplorationMode;
  filters: GraphFilters;
  glossaries: Glossary[];
  graphData: OntologyGraphData | null;
  loadingTermIds: Set<string>;
  relationTypes: GlossaryTermRelationType[];
  settings: GraphSettings;
  termAssetCounts: Record<string, number>;
}): DerivedOntologyGraph {
  const glossaryColorMap: Record<string, string> = {};
  glossaries.forEach((glossary, index) => {
    if (glossary.id) {
      glossaryColorMap[glossary.id] = GLOSSARY_COLORS[index % GLOSSARY_COLORS.length] ?? "#3062d4";
    }
  });

  if (!graphData) {
    return {
      filteredGraphData: null,
      glossaryColorMap,
      graphDataToShow: null,
      graphSearchHighlight: null,
      hierarchyGraphData: null,
      isHierarchyView: false,
      stats: null,
    };
  }

  const loadedAssetCountPerTerm: Record<string, number> = {};
  for (const edge of assetGraphData?.edges ?? []) {
    if (edge.relationType === ASSET_RELATION_TYPE) {
      loadedAssetCountPerTerm[edge.to] = (loadedAssetCountPerTerm[edge.to] ?? 0) + 1;
    }
  }

  let combinedGraphData: OntologyGraphData = graphData;
  if (explorationMode === "data") {
    const nodesWithCounts = graphData.nodes.map((node) =>
      isTermNode(node)
        ? {
            ...node,
            assetCount:
              termAssetCounts[node.id] ?? termAssetCounts[node.fullyQualifiedName ?? ""] ?? 0,
            isLoadingAssets: loadingTermIds.has(node.id),
            loadedAssetCount: loadedAssetCountPerTerm[node.id] ?? 0,
          }
        : node
    );
    const nodeIds = new Set(nodesWithCounts.map((node) => node.id));
    const nodes = [...nodesWithCounts];
    for (const node of assetGraphData?.nodes ?? []) {
      if (!nodeIds.has(node.id)) {
        nodeIds.add(node.id);
        nodes.push(node);
      }
    }
    const edgeKeys = new Set(
      graphData.edges.map((edge) => `${edge.from}-${edge.to}-${edge.relationType}`)
    );
    const edges = [...graphData.edges];
    for (const edge of assetGraphData?.edges ?? []) {
      const key = `${edge.from}-${edge.to}-${edge.relationType}`;
      if (!edgeKeys.has(key)) {
        edgeKeys.add(key);
        edges.push(edge);
      }
    }
    combinedGraphData = { edges, nodes };
  }

  let filteredNodes = [...combinedGraphData.nodes];
  let filteredEdges = [...combinedGraphData.edges];
  const glossaryFilterIds = withoutOntologyAutocompleteAll(filters.glossaryIds);
  const relationTypeFilterIds = withoutOntologyAutocompleteAll(filters.relationTypes);

  if (glossaryFilterIds.length > 0) {
    const glossaryTermIds = new Set(
      filteredNodes
        .filter(
          (node) =>
            node.type !== ASSET_NODE_TYPE &&
            node.type !== METRIC_NODE_TYPE &&
            node.glossaryId &&
            glossaryFilterIds.includes(node.glossaryId)
        )
        .map((node) => node.id)
    );
    const glossaryNeighborIds = new Set(glossaryTermIds);
    const glossaryEdgeKeys = new Set<string>();
    for (const edge of filteredEdges) {
      if (glossaryTermIds.has(edge.from) || glossaryTermIds.has(edge.to)) {
        glossaryNeighborIds.add(edge.from);
        glossaryNeighborIds.add(edge.to);
        glossaryEdgeKeys.add(ontologyEdgeKey(edge));
      }
    }
    filteredNodes = filteredNodes.filter((node) =>
      node.type === "glossary"
        ? glossaryFilterIds.includes(node.id)
        : glossaryNeighborIds.has(node.id)
    );
    filteredEdges = filteredEdges.filter((edge) => glossaryEdgeKeys.has(ontologyEdgeKey(edge)));
  }

  if (relationTypeFilterIds.length > 0) {
    const nodeTypeMap = new Map(filteredNodes.map((node) => [node.id, node.type]));
    const nodesWithAnyEdge = new Set<string>();
    for (const edge of filteredEdges) {
      nodesWithAnyEdge.add(edge.from);
      nodesWithAnyEdge.add(edge.to);
    }
    filteredEdges = filteredEdges.filter((edge) => {
      const fromType = nodeTypeMap.get(edge.from);
      const toType = nodeTypeMap.get(edge.to);
      if (
        explorationMode === "data" &&
        (fromType === ASSET_NODE_TYPE ||
          fromType === METRIC_NODE_TYPE ||
          toType === ASSET_NODE_TYPE ||
          toType === METRIC_NODE_TYPE)
      ) {
        return true;
      }
      return relationTypeFilterIds.includes(edge.relationType);
    });
    const connectedByRelationType = new Set<string>();
    for (const edge of filteredEdges) {
      connectedByRelationType.add(edge.from);
      connectedByRelationType.add(edge.to);
    }
    filteredNodes = filteredNodes.filter(
      (node) =>
        connectedByRelationType.has(node.id) ||
        (filters.showIsolatedNodes && node.type !== "glossary" && !nodesWithAnyEdge.has(node.id))
    );
  }

  if (filters.showCrossGlossaryOnly) {
    const nodeById = new Map(filteredNodes.map((node) => [node.id, node]));
    filteredEdges = filteredEdges.filter((edge) => {
      const fromGlossary = nodeById.get(edge.from)?.glossaryId;
      const toGlossary = nodeById.get(edge.to)?.glossaryId;
      return fromGlossary && toGlossary && fromGlossary !== toGlossary;
    });
    const visibleNodeIds = new Set<string>();
    for (const edge of filteredEdges) {
      visibleNodeIds.add(edge.from);
      visibleNodeIds.add(edge.to);
    }
    filteredNodes = filteredNodes.filter((node) => visibleNodeIds.has(node.id));
  }

  if (!filters.showIsolatedNodes) {
    const connectedIds = new Set<string>();
    for (const edge of filteredEdges) {
      connectedIds.add(edge.from);
      connectedIds.add(edge.to);
    }
    filteredNodes = filteredNodes.filter(
      (node) => connectedIds.has(node.id) || node.type === "glossary"
    );
  }

  const filteredGraphData = { edges: filteredEdges, nodes: filteredNodes };
  const isHierarchyView = filters.viewMode === "hierarchy";
  let hierarchyGraphData: HierarchyGraphResult | null = null;
  let baseDataForSearch: OntologyGraphData = filteredGraphData;

  if (isHierarchyView) {
    const terms = filteredGraphData.nodes.filter(
      (node) => node.type !== ASSET_NODE_TYPE && node.type !== METRIC_NODE_TYPE
    );
    const termIds = new Set(terms.map((node) => node.id));
    const relations = filteredGraphData.edges.filter(
      (edge) => termIds.has(edge.from) && termIds.has(edge.to)
    );
    const glossaryNames: Record<string, string> = {};
    for (const glossary of glossaries) {
      if (glossary.id) {
        glossaryNames[glossary.id] = glossary.displayName || glossary.name;
      }
    }
    hierarchyGraphData = buildHierarchyGraphs({
      glossaryNames,
      relationColors: RELATION_COLORS,
      relations,
      relationTypes,
      terms,
    });
    baseDataForSearch = {
      edges: hierarchyGraphData.edges,
      nodes: hierarchyGraphData.nodes,
    };
  }

  const graphSearchHighlight = computeGraphSearchHighlight(
    baseDataForSearch.nodes,
    baseDataForSearch.edges,
    filters.searchQuery,
    glossaries,
    relationTypes
  );

  let graphDataToShow = baseDataForSearch;
  if (graphSearchHighlight) {
    const visibleNodeIds = new Set(graphSearchHighlight.highlightedNodeIds);
    const visibleEdgeKeys = new Set(graphSearchHighlight.highlightedEdgeKeys);
    graphDataToShow = {
      edges: baseDataForSearch.edges.filter((edge) => visibleEdgeKeys.has(ontologyEdgeKey(edge))),
      nodes: baseDataForSearch.nodes.filter((node) => visibleNodeIds.has(node.id)),
    };
  }

  const termCount = graphDataToShow.nodes.filter(isTermNode).length;
  const metricCount = graphDataToShow.nodes.filter((node) => node.type === METRIC_NODE_TYPE).length;
  const stats: OntologyStats = {
    isolatedCount: graphDataToShow.nodes.filter((node) => node.type === "glossaryTermIsolated")
      .length,
    metricCount,
    relationCount: graphDataToShow.edges.length,
    source: dataSource,
    termCount,
  };

  return {
    filteredGraphData,
    glossaryColorMap,
    graphDataToShow,
    graphSearchHighlight,
    hierarchyGraphData,
    isHierarchyView,
    stats,
  };
}
