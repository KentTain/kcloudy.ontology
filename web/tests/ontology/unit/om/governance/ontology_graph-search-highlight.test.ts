import { describe, expect, it } from "vitest";

import { type Glossary, type GlossaryTermRelationType, RelationCategory } from "@/ontology/api/om";
import type {
  OntologyEdge,
  OntologyNode,
} from "@/ontology/components/om/governance/ontology/types";
import { computeGraphSearchHighlight } from "@/ontology/components/om/governance/ontology/utils/graph-search-highlight";

const nodes: OntologyNode[] = [
  { glossaryId: "g1", id: "a", label: "Revenue", type: "glossaryTerm" },
  { glossaryId: "g2", id: "b", label: "Profit", type: "glossaryTerm" },
];
const edges: OntologyEdge[] = [{ from: "a", label: "Synonym", relationType: "synonym", to: "b" }];
const glossaries: Glossary[] = [{ id: "g2", name: "Finance" }];
const relationTypes: GlossaryTermRelationType[] = [
  {
    category: RelationCategory.Equivalence,
    displayName: "Synonym",
    name: "synonym",
  },
];

describe("graph search highlight", () => {
  it("matches node text and keeps incident edges", () => {
    const result = computeGraphSearchHighlight(nodes, edges, "revenue", glossaries, relationTypes);

    expect(result?.highlightedNodeIds).toEqual(["a", "b"]);
    expect(result?.highlightedEdgeKeys).toHaveLength(1);
  });

  it("matches glossary and relation type text", () => {
    const glossaryResult = computeGraphSearchHighlight(
      nodes,
      edges,
      "finance",
      glossaries,
      relationTypes
    );
    const relationResult = computeGraphSearchHighlight(
      nodes,
      edges,
      "synonym",
      glossaries,
      relationTypes
    );

    expect(glossaryResult?.highlightedNodeIds).toContain("b");
    expect([...(relationResult?.highlightedNodeIds ?? [])].sort()).toEqual(["a", "b"]);
  });
});
