import { describe, expect, it } from "vitest";

import { type GlossaryTermRelationType, RelationCategory } from "@/ontology/api/om";
import type {
  OntologyEdge,
  OntologyNode,
} from "@/ontology/components/om/governance/ontology/types";
import { buildHierarchyGraphs } from "@/ontology/components/om/governance/ontology/utils/hierarchy-graph-builder";

const a: OntologyNode = {
  glossaryId: "g1",
  id: "a",
  label: "A",
  type: "glossaryTerm",
};
const b: OntologyNode = {
  glossaryId: "g1",
  id: "b",
  label: "B",
  type: "glossaryTerm",
};
const c: OntologyNode = {
  glossaryId: "g2",
  id: "c",
  label: "C",
  type: "glossaryTerm",
};

describe("hierarchy graph builder", () => {
  it("uses default hierarchical relations", () => {
    const result = buildHierarchyGraphs({
      glossaryNames: { g1: "One", g2: "Two" },
      relationColors: {},
      relations: [{ from: "a", label: "broader", relationType: "broader", to: "b" }],
      relationTypes: [],
      terms: [a, b],
    });

    expect(result.combos).toHaveLength(1);
    expect(result.edges[0]).toEqual(
      expect.objectContaining({ from: "g1::a", relationType: "broader", to: "g1::b" })
    );
  });

  it("uses custom hierarchical relation settings and copies cross-glossary nodes", () => {
    const relationTypes: GlossaryTermRelationType[] = [
      {
        category: RelationCategory.Hierarchical,
        displayName: "Contains",
        inverseRelation: "containedIn",
        name: "contains",
      },
    ];
    const relations: OntologyEdge[] = [
      { from: "a", label: "contains", relationType: "contains", to: "c" },
    ];

    const result = buildHierarchyGraphs({
      glossaryNames: { g1: "One", g2: "Two" },
      relationColors: {},
      relations,
      relationTypes,
      terms: [a, c],
    });

    expect(result.nodes.map((node) => node.id)).toEqual(expect.arrayContaining(["g1::c", "g2::a"]));
    expect(result.edges).toEqual(
      expect.arrayContaining([expect.objectContaining({ inverseRelationType: "containedIn" })])
    );
  });
});
