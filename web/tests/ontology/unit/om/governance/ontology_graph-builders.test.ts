import { describe, expect, it } from "vitest";

import type { Glossary, GlossaryTerm, Metric, RdfGraphData } from "@/ontology/api/om";
import {
  buildGraphFromAllTerms,
  convertRdfGraphToOntologyGraph,
  isRdfGraphLabelQualityUsable,
  mergeMetricsIntoGraph,
} from "@/ontology/components/om/governance/ontology/utils/graph-builders";

const glossary: Glossary = {
  fullyQualifiedName: "Business",
  id: "11111111-1111-4111-8111-111111111111",
  name: "Business",
};

const parentId = "22222222-2222-4222-8222-222222222222";
const childId = "33333333-3333-4333-8333-333333333333";
const relatedId = "44444444-4444-4444-8444-444444444444";

function term(partial: Partial<GlossaryTerm>): GlossaryTerm {
  return {
    glossary,
    id: partial.id ?? parentId,
    name: partial.name ?? "Term",
    ...partial,
  };
}

describe("ontology graph builders", () => {
  it("builds term, parent and related edges while skipping invalid UUID nodes", () => {
    const graph = buildGraphFromAllTerms([
      term({ children: [{ id: childId, name: "Child" }], id: parentId, name: "Parent" }),
      term({ id: childId, name: "Child", parent: { id: parentId, name: "Parent" } }),
      term({
        id: relatedId,
        name: "Related",
        relatedTerms: [{ relationType: "synonym", term: { id: childId, name: "Child" } }],
      }),
      term({ id: "not-a-uuid", name: "Bad" }),
    ]);

    expect(graph.nodes.map((node) => node.id).sort()).toEqual([parentId, childId, relatedId]);
    expect(graph.edges).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ from: parentId, relationType: "parentOf", to: childId }),
        expect.objectContaining({ from: relatedId, relationType: "synonym", to: childId }),
      ])
    );
  });

  it("converts RDF graph data with glossary and label fallbacks", () => {
    const rdf: RdfGraphData = {
      edges: [{ from: "a", to: "b" }],
      nodes: [
        {
          fullyQualifiedName: "Business.Revenue",
          id: "a",
          label: "55555555-5555-4555-8555-555555555555",
        },
        { group: "Business", id: "b", title: "Profit" },
      ],
    };

    const graph = convertRdfGraphToOntologyGraph(rdf, [glossary]);

    expect(graph.nodes[0]).toEqual(
      expect.objectContaining({ glossaryId: glossary.id, label: "Revenue" })
    );
    expect(graph.edges[0]).toEqual(expect.objectContaining({ relationType: "relatedTo" }));
    expect(isRdfGraphLabelQualityUsable(rdf)).toBe(false);
  });

  it("merges glossary-tagged metrics into the model graph", () => {
    const base = buildGraphFromAllTerms([
      term({
        fullyQualifiedName: "Business.Revenue",
        id: parentId,
        name: "Revenue",
      }),
    ]);
    const metrics: Metric[] = [
      {
        id: "66666666-6666-4666-8666-666666666666",
        name: "Revenue Metric",
        tags: [{ source: "Glossary", tagFQN: "Business.Revenue" }],
      },
    ];

    const graph = mergeMetricsIntoGraph(base, metrics);

    expect(graph?.nodes.some((node) => node.type === "metric")).toBe(true);
    expect(graph?.edges).toEqual(
      expect.arrayContaining([expect.objectContaining({ relationType: "metricFor", to: parentId })])
    );
  });
});
