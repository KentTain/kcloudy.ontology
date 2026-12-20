import type { Glossary, GlossaryTermRelationType } from "@/ontology/api/om";
import type { OntologyEdge, OntologyNode } from "../types";

export interface GraphSearchHighlightInput {
  active: boolean;
  highlightedEdgeKeys: readonly string[];
  highlightedGlossaryIds: readonly string[];
  highlightedNodeIds: readonly string[];
}

function normalize(value: string): string {
  return value.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
}

function textMatches(query: string, value?: string) {
  return value ? normalize(value).includes(query) : false;
}

export function ontologyEdgeKey(edge: Pick<OntologyEdge, "from" | "relationType" | "to">) {
  return `${edge.from}::${edge.to}::${edge.relationType}`;
}

export function computeGraphSearchHighlight(
  nodes: OntologyNode[],
  edges: OntologyEdge[],
  rawQuery: string,
  glossaries: Glossary[],
  relationTypes: GlossaryTermRelationType[]
): GraphSearchHighlightInput | null {
  const query = normalize(rawQuery.trim());
  if (!query) {
    return null;
  }

  const entityMatchedNodeIds = new Set<string>();
  const highlightedGlossaryIds = new Set<string>();

  for (const node of nodes) {
    if (
      textMatches(query, node.label) ||
      textMatches(query, node.fullyQualifiedName) ||
      textMatches(query, node.description)
    ) {
      entityMatchedNodeIds.add(node.id);
    }
  }

  for (const glossary of glossaries) {
    if (
      glossary.id &&
      (textMatches(query, glossary.name) ||
        textMatches(query, glossary.displayName) ||
        textMatches(query, glossary.fullyQualifiedName) ||
        textMatches(query, glossary.description))
    ) {
      highlightedGlossaryIds.add(glossary.id);
    }
  }

  for (const node of nodes) {
    if (node.glossaryId && highlightedGlossaryIds.has(node.glossaryId)) {
      entityMatchedNodeIds.add(node.id);
    }
    if (node.type === "glossary" && highlightedGlossaryIds.has(node.id)) {
      entityMatchedNodeIds.add(node.id);
    }
  }

  const matchedRelationNames = new Set<string>();
  for (const relationType of relationTypes) {
    if (
      textMatches(query, relationType.name) ||
      textMatches(query, relationType.displayName) ||
      textMatches(query, relationType.description)
    ) {
      matchedRelationNames.add(relationType.name);
    }
  }

  const highlightedEdgeKeys = new Set<string>();
  for (const edge of edges) {
    if (
      entityMatchedNodeIds.has(edge.from) ||
      entityMatchedNodeIds.has(edge.to) ||
      matchedRelationNames.has(edge.relationType) ||
      textMatches(query, edge.relationType)
    ) {
      highlightedEdgeKeys.add(ontologyEdgeKey(edge));
    }
  }

  const highlightedNodeIds = new Set(entityMatchedNodeIds);
  for (const edge of edges) {
    if (highlightedEdgeKeys.has(ontologyEdgeKey(edge))) {
      highlightedNodeIds.add(edge.from);
      highlightedNodeIds.add(edge.to);
    }
  }

  return {
    active: true,
    highlightedEdgeKeys: Array.from(highlightedEdgeKeys).sort(),
    highlightedGlossaryIds: Array.from(highlightedGlossaryIds).sort(),
    highlightedNodeIds: Array.from(highlightedNodeIds).sort(),
  };
}
