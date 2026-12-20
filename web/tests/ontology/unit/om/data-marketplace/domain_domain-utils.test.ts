import { describe, expect, it } from "vitest";

import {
  buildAssetPickerExcludeFilter,
  buildDomainScopedAssetFilter,
} from "@/ontology/components/om/data-marketplace/domain/domain-utils";

describe("domain asset query filters", () => {
  it("builds the OpenMetadata domain asset-list filter", () => {
    expect(buildDomainScopedAssetFilter("Business.Sales")).toEqual({
      query: {
        bool: {
          must: [
            {
              bool: {
                should: [
                  { term: { "domains.fullyQualifiedName": "Business.Sales" } },
                  { prefix: { "domains.fullyQualifiedName": "Business.Sales." } },
                ],
              },
            },
          ],
          must_not: [{ terms: { entityType: ["dataProduct", "tableColumn"] } }],
        },
      },
    });
  });

  it("builds the OpenMetadata domain asset-selection exclusions", () => {
    expect(buildAssetPickerExcludeFilter("Business.Sales")).toEqual({
      query: {
        bool: {
          must: [
            {
              bool: {
                must_not: [{ term: { "domains.fullyQualifiedName": "Business.Sales" } }],
              },
            },
            {
              bool: {
                must_not: [{ terms: { entityType: ["tableColumn"] } }],
              },
            },
          ],
        },
      },
    });
  });
});
