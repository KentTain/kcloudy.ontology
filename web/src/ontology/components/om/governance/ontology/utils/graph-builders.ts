import type {
  EntityReference,
  Glossary,
  GlossaryTerm,
  MetadataAsset,
  Metric,
  RdfGraphData,
  TagLabel,
} from "@/ontology/api/om";
import {
  ASSET_NODE_TYPE,
  ASSET_RELATION_TYPE,
  METRIC_NODE_TYPE,
  METRIC_RELATION_TYPE,
} from "../constants";
import type { OntologyEdge, OntologyGraphData, OntologyNode } from "../types";

export function isValidUUID(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
}

export function isTermNode(node: OntologyNode): boolean {
  return node.type === "glossaryTerm" || node.type === "glossaryTermIsolated";
}

export function isDataAssetLikeNode(node: OntologyNode): boolean {
  return node.type === ASSET_NODE_TYPE || node.type === METRIC_NODE_TYPE;
}

function relationRefId(relation: unknown): string | undefined {
  if (!relation || typeof relation !== "object") {
    return undefined;
  }
  const record = relation as Record<string, unknown>;
  const term = record.term;
  if (term && typeof term === "object") {
    const id = (term as Record<string, unknown>).id;
    return typeof id === "string" ? id : undefined;
  }
  const id = record.id;
  return typeof id === "string" ? id : undefined;
}

function relationType(relation: unknown): string {
  if (!relation || typeof relation !== "object") {
    return "relatedTo";
  }
  const value = (relation as Record<string, unknown>).relationType;
  return typeof value === "string" && value ? value : "relatedTo";
}

function glossaryReference(term: GlossaryTerm): EntityReference | undefined {
  if (!term.glossary || typeof term.glossary === "string") {
    return undefined;
  }
  return term.glossary;
}

export function buildGraphFromAllTerms(terms: GlossaryTerm[]): OntologyGraphData {
  const nodesMap = new Map<string, OntologyNode>();
  const edges: OntologyEdge[] = [];
  const edgeSet = new Set<string>();

  for (const term of terms) {
    if (!term.id || !isValidUUID(term.id)) {
      continue;
    }

    const hasRelations =
      Boolean(term.parent) || Boolean(term.children?.length) || Boolean(term.relatedTerms?.length);
    const glossary = glossaryReference(term);
    nodesMap.set(term.id, {
      description: term.description,
      fullyQualifiedName: term.fullyQualifiedName,
      glossaryId: glossary?.id,
      group: glossary?.displayName ?? glossary?.name,
      id: term.id,
      label: term.displayName || term.name,
      owners: term.owners,
      type: hasRelations ? "glossaryTerm" : "glossaryTermIsolated",
    });

    for (const relation of term.relatedTerms ?? []) {
      const targetId = relationRefId(relation);
      const type = relationType(relation);
      if (!targetId || !isValidUUID(targetId)) {
        continue;
      }
      const edgeKey = `${[term.id, targetId].sort().join("-")}|${type}`;
      if (edgeSet.has(edgeKey)) {
        continue;
      }
      edgeSet.add(edgeKey);
      edges.push({
        from: term.id,
        label: type,
        relationType: type,
        to: targetId,
      });
    }

    if (term.parent?.id && isValidUUID(term.parent.id)) {
      const edgeKey = `parent-${term.parent.id}-${term.id}`;
      if (!edgeSet.has(edgeKey)) {
        edgeSet.add(edgeKey);
        edges.push({
          from: term.parent.id,
          label: "Parent",
          relationType: "parentOf",
          to: term.id,
        });
      }
    }
  }

  const nodeIds = new Set(nodesMap.keys());
  return {
    edges: edges.filter((edge) => nodeIds.has(edge.from) && nodeIds.has(edge.to)),
    nodes: Array.from(nodesMap.values()),
  };
}

export function convertRdfGraphToOntologyGraph(
  rdfData: RdfGraphData,
  glossaries: Glossary[]
): OntologyGraphData {
  const glossaryNameToId = new Map<string, string>();
  for (const glossary of glossaries) {
    if (!glossary.id) {
      continue;
    }
    glossaryNameToId.set(glossary.name.toLowerCase(), glossary.id);
    if (glossary.fullyQualifiedName) {
      glossaryNameToId.set(glossary.fullyQualifiedName.toLowerCase(), glossary.id);
    }
  }

  const nodes: OntologyNode[] = rdfData.nodes.map((node) => {
    let glossaryId = node.glossaryId;
    if (!glossaryId && node.group) {
      glossaryId = glossaryNameToId.get(node.group.toLowerCase());
    }
    if (!glossaryId && node.fullyQualifiedName) {
      const glossaryName = node.fullyQualifiedName.split(".")[0] ?? "";
      glossaryId = glossaryNameToId.get(glossaryName.toLowerCase());
    }

    const labelIsUuid = node.label ? isValidUUID(node.label) : false;
    const label =
      !node.label || labelIsUuid
        ? (node.fullyQualifiedName?.split(".").at(-1) ?? node.title ?? node.id)
        : node.label;

    return {
      description: node.description,
      fullyQualifiedName: node.fullyQualifiedName,
      glossaryId,
      group: node.group,
      id: node.id,
      label,
      type: node.type || "glossaryTerm",
    };
  });

  const edgeMap = new Map<string, OntologyEdge>();
  for (const edge of rdfData.edges ?? []) {
    const type = edge.relationType || "relatedTo";
    const key = `${[edge.from, edge.to].sort().join("-")}|${type}`;
    if (edgeMap.has(key)) {
      continue;
    }
    edgeMap.set(key, {
      from: edge.from,
      label: edge.label || type,
      relationType: type,
      to: edge.to,
    });
  }

  return { edges: Array.from(edgeMap.values()), nodes };
}

export function isRdfGraphLabelQualityUsable(data: RdfGraphData): boolean {
  if (data.nodes.length === 0) {
    return false;
  }
  const badLabels = data.nodes.filter((node) => !node.label || isValidUUID(node.label));
  return badLabels.length <= data.nodes.length / 2;
}

export function buildGraphFromCounts(
  counts: Record<string, number>,
  glossaries: Glossary[]
): OntologyGraphData {
  const fqnSet = new Set(Object.keys(counts));
  const edges: OntologyEdge[] = [];
  const edgeSet = new Set<string>();
  const nodes: OntologyNode[] = [];

  for (const fqn of fqnSet) {
    const parts = fqn.split(".");
    const glossaryFqn = parts[0];
    const glossary = glossaries.find(
      (item) => item.fullyQualifiedName === glossaryFqn || item.name === glossaryFqn
    );
    nodes.push({
      assetCount: counts[fqn] ?? 0,
      fullyQualifiedName: fqn,
      glossaryId: glossary?.id,
      group: glossary?.displayName ?? glossary?.name ?? glossaryFqn,
      id: fqn,
      label: parts.at(-1) ?? fqn,
      type: "glossaryTerm",
    });

    if (parts.length > 2) {
      const parentFqn = parts.slice(0, -1).join(".");
      const key = `parent-${parentFqn}-${fqn}`;
      if (fqnSet.has(parentFqn) && !edgeSet.has(key)) {
        edgeSet.add(key);
        edges.push({
          from: parentFqn,
          label: "Parent",
          relationType: "parentOf",
          to: fqn,
        });
      }
    }
  }

  return { edges, nodes };
}

function glossaryTags(tags?: TagLabel[]) {
  return tags?.filter((tag) => tag.source === "Glossary" && tag.tagFQN) ?? [];
}

export function mergeMetricsIntoGraph(
  graph: OntologyGraphData | null,
  metrics: Metric[]
): OntologyGraphData | null {
  if (!graph || metrics.length === 0) {
    return graph;
  }

  const nodes = [...graph.nodes];
  const edges = [...graph.edges];
  const nodeIds = new Set(nodes.map((node) => node.id));
  const edgeKeys = new Set(edges.map((edge) => `${edge.from}-${edge.to}-${edge.relationType}`));
  const termByFqn = new Map<string, OntologyNode>();
  for (const node of nodes) {
    if (node.fullyQualifiedName && isTermNode(node)) {
      termByFqn.set(node.fullyQualifiedName, node);
    }
  }

  for (const metric of metrics) {
    if (!metric.id) {
      continue;
    }
    const relatedTerms = glossaryTags(metric.tags)
      .map((tag) => termByFqn.get(tag.tagFQN))
      .filter((node): node is OntologyNode => Boolean(node));
    if (relatedTerms.length === 0) {
      continue;
    }

    if (!nodeIds.has(metric.id)) {
      nodes.push({
        description: metric.description,
        entityRef: {
          description: metric.description,
          displayName: metric.displayName,
          fullyQualifiedName: metric.fullyQualifiedName,
          id: metric.id,
          name: metric.name,
          type: "metric",
        },
        fullyQualifiedName: metric.fullyQualifiedName,
        group: "Metrics",
        id: metric.id,
        label: metric.displayName || metric.name,
        originalLabel: metric.displayName || metric.name,
        owners: metric.owners,
        type: METRIC_NODE_TYPE,
      });
      nodeIds.add(metric.id);
    }

    for (const term of relatedTerms) {
      const key = `${metric.id}-${term.id}-${METRIC_RELATION_TYPE}`;
      if (edgeKeys.has(key)) {
        continue;
      }
      edgeKeys.add(key);
      edges.push({
        from: metric.id,
        label: "Metric for",
        relationType: METRIC_RELATION_TYPE,
        to: term.id,
      });
    }
  }

  return { edges, nodes };
}

export function searchHitSourceToEntityRef(source: MetadataAsset): EntityReference | null {
  const type = source.entityType ?? source.type;
  if (!source.id || !type || !source.fullyQualifiedName) {
    return null;
  }

  return {
    description: source.description,
    displayName: source.displayName,
    fullyQualifiedName: source.fullyQualifiedName,
    id: source.id,
    name: source.name,
    type: String(type),
  };
}

export function buildAssetGraphForTerm(
  term: OntologyNode,
  assets: MetadataAsset[]
): OntologyGraphData {
  const nodes: OntologyNode[] = [];
  const edges: OntologyEdge[] = [];

  for (const asset of assets) {
    const entityRef = searchHitSourceToEntityRef(asset);
    if (!entityRef) {
      continue;
    }
    const id = `${term.id}::asset::${entityRef.id}`;
    nodes.push({
      description: asset.description,
      entityRef,
      fullyQualifiedName: asset.fullyQualifiedName,
      group: asset.service?.displayName ?? asset.service?.name ?? "Assets",
      id,
      label: asset.displayName || asset.name,
      originalLabel: asset.displayName || asset.name,
      searchSource: asset as unknown as Record<string, unknown>,
      type: ASSET_NODE_TYPE,
    });
    edges.push({
      from: id,
      label: "Tagged with",
      relationType: ASSET_RELATION_TYPE,
      to: term.id,
    });
  }

  return { edges, nodes };
}
