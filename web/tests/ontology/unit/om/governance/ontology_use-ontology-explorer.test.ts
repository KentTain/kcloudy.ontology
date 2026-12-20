import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { defineComponent } from "vue";

import type { GlossaryTerm } from "@/ontology/api/om";
import {
  scopeTermsToCurrentTerm,
  useOntologyExplorer,
} from "@/ontology/components/om/governance/ontology/composables/use-ontology-explorer";

vi.hoisted(() => {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      clear() {},
      getItem: () => null,
      key: () => null,
      length: 0,
      removeItem() {},
      setItem() {},
    },
  });
});

describe("scopeTermsToCurrentTerm", () => {
  it("keeps the current hierarchy and directly related terms only", () => {
    const terms: GlossaryTerm[] = [
      {
        children: [{ id: "current", type: "glossaryTerm" }],
        fullyQualifiedName: "sales.root",
        id: "root",
        name: "root",
      },
      {
        children: [{ id: "child", type: "glossaryTerm" }],
        fullyQualifiedName: "sales.root.current",
        id: "current",
        name: "current",
        parent: { id: "root", type: "glossaryTerm" },
        relatedTerms: [
          { relationType: "relatedTo", term: { id: "related", type: "glossaryTerm" } },
        ],
      },
      {
        fullyQualifiedName: "sales.root.current.child",
        id: "child",
        name: "child",
        parent: { id: "current", type: "glossaryTerm" },
      },
      { fullyQualifiedName: "sales.related", id: "related", name: "related" },
      { fullyQualifiedName: "sales.unrelated", id: "unrelated", name: "unrelated" },
    ];

    expect(scopeTermsToCurrentTerm(terms, "current").map((term) => term.id)).toEqual([
      "root",
      "current",
      "child",
      "related",
    ]);
  });

  it("does not fall back to the whole glossary when the term is missing", () => {
    expect(scopeTermsToCurrentTerm([{ id: "other", name: "other" }], "missing")).toEqual([]);
  });
});

describe("useOntologyExplorer", () => {
  it("restores the saved model graph locally after a glossary data-mode round trip", async () => {
    let explorer!: ReturnType<typeof useOntologyExplorer>;
    const wrapper = mount(
      defineComponent(() => {
        explorer = useOntologyExplorer({ glossaryId: "glossary-1", scope: "glossary" });
        return () => null;
      })
    );
    const modelGraph = {
      edges: [{ from: "term-1", relationType: "relatedTo", to: "term-2" }],
      nodes: [
        { id: "term-1", label: "客户", type: "glossaryTerm" as const },
        { id: "term-2", label: "订单", type: "glossaryTerm" as const },
      ],
    };
    explorer.graphData.value = modelGraph as never;

    await explorer.switchExplorationMode("data");
    explorer.graphData.value = {
      edges: [],
      nodes: [{ id: "data-term", label: "数据术语", type: "glossaryTerm" }],
    } as never;
    await explorer.switchExplorationMode("model");

    expect(explorer.graphData.value).toStrictEqual(modelGraph);

    wrapper.unmount();
  });
});
