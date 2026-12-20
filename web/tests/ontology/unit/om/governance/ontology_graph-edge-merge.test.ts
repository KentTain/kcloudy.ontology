import { describe, expect, it } from "vitest";

import { type GlossaryTermRelationType, RelationCategory } from "@/ontology/api/om";
import type { OntologyEdge } from "@/ontology/components/om/governance/ontology/types";
import { mergeOntologyEdges } from "@/ontology/components/om/governance/ontology/utils/graph-edge-merge";

describe("graph edge merge", () => {
  it("merges reverse symmetric relations into one bidirectional edge", () => {
    const edges: OntologyEdge[] = [
      { from: "a", label: "relatedTo", relationType: "relatedTo", to: "b" },
      { from: "b", label: "relatedTo", relationType: "relatedTo", to: "a" },
    ];

    expect(mergeOntologyEdges(edges)).toEqual([
      expect.objectContaining({
        from: "a",
        isBidirectional: true,
        relationType: "relatedTo",
        to: "b",
      }),
    ]);
  });

  it("merges inverse configured relations and keeps inverse label", () => {
    const relationTypes: GlossaryTermRelationType[] = [
      {
        category: RelationCategory.Hierarchical,
        displayName: "Broader",
        inverseRelation: "narrower",
        name: "broader",
      },
    ];
    const edges: OntologyEdge[] = [
      { from: "a", label: "broader", relationType: "broader", to: "b" },
      { from: "b", label: "narrower", relationType: "narrower", to: "a" },
    ];

    expect(mergeOntologyEdges(edges, relationTypes)).toEqual([
      expect.objectContaining({
        inverseRelationType: "narrower",
        isBidirectional: true,
        relationType: "broader",
      }),
    ]);
  });
});
