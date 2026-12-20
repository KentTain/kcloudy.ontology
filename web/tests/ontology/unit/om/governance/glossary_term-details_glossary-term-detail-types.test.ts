import { describe, expect, it } from "vitest";

import {
  buildGlossaryTermAssetQueryFilter,
  buildGlossaryTermDataQualityFilters,
  GLOSSARY_TERM_DETAIL_TABS,
  normalizeRelatedTerms,
  parseGlossaryTermDetailRouteParam,
  referenceDisplayName,
  relationTypeDisplayName,
  termDetailPath,
  termDisplayName,
} from "@/ontology/components/om/governance/glossary/term-details/glossary-term-detail-types";

describe("glossary term detail types", () => {
  it("keeps the required tab order and route values", () => {
    expect(GLOSSARY_TERM_DETAIL_TABS.map((tab) => tab.value)).toEqual([
      "overview",
      "glossary_terms",
      "assets",
      "activity_feed",
      "relations_graph",
      "custom_properties",
      "data_observability",
    ]);
  });

  it("parses the default, valid and invalid tabs", () => {
    expect(parseGlossaryTermDetailRouteParam("sales.customer")).toEqual({
      fqn: "sales.customer",
      hasUnknownTab: false,
      tab: "overview",
    });
    expect(parseGlossaryTermDetailRouteParam(["sales.customer", "assets"])).toEqual({
      fqn: "sales.customer",
      hasUnknownTab: false,
      tab: "assets",
    });
    expect(parseGlossaryTermDetailRouteParam(["sales.customer", "unknown"])).toEqual({
      fqn: "sales.customer",
      hasUnknownTab: true,
      tab: "overview",
    });
  });

  it("decodes the FQN once and preserves hierarchy punctuation", () => {
    expect(parseGlossaryTermDetailRouteParam(["sales%252Ecustomer", "overview"]).fqn).toBe(
      "sales%2Ecustomer"
    );
    expect(parseGlossaryTermDetailRouteParam(["sales.customer.child", "overview"]).fqn).toBe(
      "sales.customer.child"
    );
  });

  it("builds stable term paths", () => {
    expect(termDetailPath("销售术语.客户")).toBe(
      "/ontology/governance/glossary/%E9%94%80%E5%94%AE%E6%9C%AF%E8%AF%AD.%E5%AE%A2%E6%88%B7"
    );
    expect(termDetailPath("sales.customer", "activity_feed")).toBe(
      "/ontology/governance/glossary/sales.customer/activity_feed"
    );
  });

  it("uses documented display fallbacks", () => {
    expect(
      termDisplayName({
        displayName: "客户",
        fullyQualifiedName: "sales.customer",
        name: "customer",
      })
    ).toBe("客户");
    expect(termDisplayName({ fullyQualifiedName: "sales.customer", name: "customer" })).toBe(
      "customer"
    );
    expect(referenceDisplayName({ fullyQualifiedName: "sales.owner", id: "1", type: "user" })).toBe(
      "sales.owner"
    );
  });

  it("normalizes both related-term payload shapes", () => {
    expect(
      normalizeRelatedTerms([
        { fullyQualifiedName: "sales.a", id: "a", type: "glossaryTerm" },
        {
          relationType: "broader",
          term: { fullyQualifiedName: "sales.b", id: "b", type: "glossaryTerm" },
        },
      ])
    ).toEqual([
      {
        relationType: "relatedTo",
        term: { fullyQualifiedName: "sales.a", id: "a", type: "glossaryTerm" },
      },
      {
        relationType: "broader",
        term: { fullyQualifiedName: "sales.b", id: "b", type: "glossaryTerm" },
      },
    ]);
  });

  it("uses relation display names from settings and preserves unmatched names", () => {
    const relationTypes = [
      { displayName: "相关", name: "relatedTo" },
      { displayName: "上位词", name: "broader" },
      { displayName: "隶属于", name: "partOf" },
    ];

    expect(relationTypeDisplayName("relatedTo", relationTypes)).toBe("相关");
    expect(relationTypeDisplayName("broader", relationTypes)).toBe("上位词");
    expect(relationTypeDisplayName("partOf", relationTypes)).toBe("隶属于");
    expect(relationTypeDisplayName("customRelation", relationTypes)).toBe("customRelation");
    expect(relationTypeDisplayName("relatedTo")).toBe("relatedTo");
    expect(relationTypeDisplayName()).toBe("--");
  });

  it("fixes assets and data quality to the current term FQN", () => {
    expect(buildGlossaryTermAssetQueryFilter("sales.customer")).toMatchObject({
      query: { bool: { must: [{ term: { "tags.tagFQN": "sales.customer" } }] } },
    });
    expect(buildGlossaryTermDataQualityFilters("sales.customer")).toEqual({
      glossaryTerms: ["sales.customer"],
    });
  });
});
