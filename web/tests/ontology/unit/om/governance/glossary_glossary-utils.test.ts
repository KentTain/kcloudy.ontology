import { describe, expect, it } from "vitest";

import type { TermRelation } from "@/ontology/api/om";
import {
  stripHtml,
  termRelationsFromOptions,
} from "@/ontology/components/om/governance/glossary/glossary-utils";

describe("glossary-utils", () => {
  it("converts rich-text descriptions to compact plain text", () => {
    expect(stripHtml("<p>第一段</p><p>第二段</p>")).toBe("第一段 第二段");
    expect(stripHtml()).toBe("");
  });

  it("keeps existing related term relation payloads when editing", () => {
    const existing: TermRelation[] = [
      {
        relationType: "synonym",
        term: {
          fullyQualifiedName: "glossary.customer",
          id: "term-1",
          name: "customer",
          type: "glossaryTerm",
        },
      },
    ];

    expect(
      termRelationsFromOptions(
        [
          {
            label: "Customer",
            value: "glossary.customer",
          },
        ],
        existing
      )
    ).toEqual(existing);
  });

  it("builds term relation objects for newly selected related terms", () => {
    expect(
      termRelationsFromOptions([
        {
          label: "Address",
          raw: {
            displayName: "Address",
            fullyQualifiedName: "glossary.address",
            id: "term-2",
            name: "address",
          },
          tag: {
            displayName: "Address",
            name: "address",
            tagFQN: "glossary.address",
          },
          value: "glossary.address",
        },
      ])
    ).toEqual([
      {
        relationType: "relatedTo",
        term: {
          displayName: "Address",
          fullyQualifiedName: "glossary.address",
          id: "term-2",
          name: "address",
          type: "glossaryTerm",
        },
      },
    ]);
  });
});
