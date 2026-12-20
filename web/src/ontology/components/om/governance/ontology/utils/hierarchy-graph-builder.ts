import type { GlossaryTermRelationType } from "@/ontology/api/om";
import type {
  HierarchyComboInfo,
  HierarchyGraphResult,
  HierarchyNode,
  OntologyEdge,
  OntologyNode,
} from "../types";

const DEFAULT_HIERARCHICAL_RELATION_TYPES = new Set([
  "broader",
  "narrower",
  "partOf",
  "hasPart",
  "parentOf",
]);

function isHierarchicalCategory(category: unknown) {
  return typeof category === "string" && category.toLowerCase() === "hierarchical";
}

function getHierarchicalRelationTypes(relationTypes: GlossaryTermRelationType[]) {
  const configured = relationTypes
    .filter((item) => isHierarchicalCategory(item.category))
    .map((item) => item.name);

  return configured.length > 0 ? new Set(configured) : new Set(DEFAULT_HIERARCHICAL_RELATION_TYPES);
}

function buildRelationMaps(relationTypes: GlossaryTermRelationType[]) {
  const inverseMap: Record<string, string> = {
    broader: "narrower",
    childOf: "parentOf",
    hasPart: "partOf",
    narrower: "broader",
    parentOf: "childOf",
    partOf: "hasPart",
  };
  const parentSideTypes = new Set(["broader", "hasPart", "parentOf"]);

  for (const relationType of relationTypes) {
    if (relationType.inverseRelation) {
      inverseMap[relationType.name] = relationType.inverseRelation;
      inverseMap[relationType.inverseRelation] = relationType.name;
    }
    if (isHierarchicalCategory(relationType.category)) {
      parentSideTypes.add(relationType.name);
    }
  }

  return { inverseMap, parentSideTypes };
}

function normalizeParentChild(edge: OntologyEdge, parentSideTypes: Set<string>) {
  return parentSideTypes.has(edge.relationType)
    ? { child: edge.to, parent: edge.from }
    : { child: edge.from, parent: edge.to };
}

function scopeId(glossaryId: string, termId: string) {
  return `${glossaryId}::${termId}`;
}

export function buildHierarchyGraphs({
  glossaryNames,
  relationColors,
  relationTypes,
  relations,
  terms,
}: {
  glossaryNames: Record<string, string>;
  relationColors: Record<string, string>;
  relationTypes: GlossaryTermRelationType[];
  relations: OntologyEdge[];
  terms: OntologyNode[];
}): HierarchyGraphResult {
  const hierarchicalTypes = getHierarchicalRelationTypes(relationTypes);
  const hierarchicalEdges = relations.filter((edge) => hierarchicalTypes.has(edge.relationType));
  const { inverseMap, parentSideTypes } = buildRelationMaps(relationTypes);
  const termById = new Map(terms.map((term) => [term.id, term]));
  const termsWithHierarchicalRelation = new Set<string>();
  const parentToChildren = new Map<string, Set<string>>();
  const childToParents = new Map<string, Set<string>>();

  for (const edge of hierarchicalEdges) {
    const { child, parent } = normalizeParentChild(edge, parentSideTypes);
    if (!termById.has(parent) || !termById.has(child)) {
      continue;
    }
    termsWithHierarchicalRelation.add(parent);
    termsWithHierarchicalRelation.add(child);
    if (!parentToChildren.has(parent)) {
      parentToChildren.set(parent, new Set());
    }
    parentToChildren.get(parent)?.add(child);
    if (!childToParents.has(child)) {
      childToParents.set(child, new Set());
    }
    childToParents.get(child)?.add(parent);
  }

  const glossariesWithTerms = new Map<string, Set<string>>();
  for (const term of terms) {
    if (!term.glossaryId) {
      continue;
    }
    if (!glossariesWithTerms.has(term.glossaryId)) {
      glossariesWithTerms.set(term.glossaryId, new Set());
    }
    glossariesWithTerms.get(term.glossaryId)?.add(term.id);
  }

  function collectReachable(seedIds: Set<string>) {
    const reachable = new Set(seedIds);
    let frontier = new Set(seedIds);
    while (frontier.size > 0) {
      const next = new Set<string>();
      for (const termId of frontier) {
        for (const child of parentToChildren.get(termId) ?? []) {
          if (!reachable.has(child)) {
            reachable.add(child);
            next.add(child);
          }
        }
        for (const parent of childToParents.get(termId) ?? []) {
          if (!reachable.has(parent)) {
            reachable.add(parent);
            next.add(parent);
          }
        }
      }
      frontier = next;
    }
    return reachable;
  }

  const combos: HierarchyComboInfo[] = [];
  const nodes: HierarchyNode[] = [];
  const edges: OntologyEdge[] = [];
  const edgeKeys = new Set<string>();

  for (const [glossaryId, seedTermIds] of glossariesWithTerms) {
    const reachable = collectReachable(seedTermIds);
    const comboNodes: HierarchyNode[] = [];
    const nodeIdsInCombo = new Set<string>();

    for (const termId of reachable) {
      if (!termsWithHierarchicalRelation.has(termId)) {
        continue;
      }
      const term = termById.get(termId);
      if (!term) {
        continue;
      }
      const id = scopeId(glossaryId, termId);
      nodeIdsInCombo.add(id);
      const originalGlossary =
        term.glossaryId && term.glossaryId !== glossaryId ? term.glossaryId : undefined;
      comboNodes.push({
        ...term,
        glossaryId,
        glossaryName: originalGlossary
          ? (glossaryNames[originalGlossary] ?? originalGlossary)
          : undefined,
        id,
        originalGlossary,
        originalNode: term,
        termId,
      });
    }

    const keptEdges: OntologyEdge[] = [];
    for (const edge of hierarchicalEdges) {
      const { child, parent } = normalizeParentChild(edge, parentSideTypes);
      const from = scopeId(glossaryId, parent);
      const to = scopeId(glossaryId, child);
      if (!nodeIdsInCombo.has(from) || !nodeIdsInCombo.has(to)) {
        continue;
      }
      const parentTerm = termById.get(parent);
      const childTerm = termById.get(child);
      if (parentTerm?.glossaryId !== glossaryId && childTerm?.glossaryId !== glossaryId) {
        continue;
      }
      const wasFlipped = !parentSideTypes.has(edge.relationType);
      const parentRelationType = wasFlipped
        ? (inverseMap[edge.relationType] ?? edge.relationType)
        : edge.relationType;
      const key = `${from}-${to}-${parentRelationType}`;
      if (edgeKeys.has(key)) {
        continue;
      }
      edgeKeys.add(key);
      keptEdges.push({
        from,
        inverseRelationType: inverseMap[parentRelationType],
        label: parentRelationType,
        relationType: parentRelationType,
        to,
      });
    }

    const visibleNodeIds = new Set<string>();
    for (const edge of keptEdges) {
      visibleNodeIds.add(edge.from);
      visibleNodeIds.add(edge.to);
    }
    for (const node of comboNodes) {
      const term = termById.get(node.termId);
      if (term?.glossaryId === glossaryId) {
        visibleNodeIds.add(node.id);
      }
    }

    const nodesToShow = comboNodes.filter((node) => visibleNodeIds.has(node.id));
    if (nodesToShow.length === 0) {
      continue;
    }
    combos.push({
      glossaryId,
      id: `hierarchy-combo-${glossaryId}`,
      label:
        glossaryNames[glossaryId] ?? nodesToShow.find((node) => node.group)?.group ?? glossaryId,
    });
    nodes.push(...nodesToShow);
    edges.push(
      ...keptEdges.map((edge) => ({
        ...edge,
        label: edge.label || edge.relationType,
        relationType:
          relationColors[edge.relationType] === undefined ? edge.relationType : edge.relationType,
      }))
    );
  }

  return { combos, edges, nodes };
}
