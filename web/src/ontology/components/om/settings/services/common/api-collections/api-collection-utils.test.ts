import { describe, expect, it } from "vitest";

import type { ApiCollectionEntity } from "@/ontology/api/om";
import { decodeFqnRouteParam, encodeFqnRouteParam } from "../service-detail/service-detail-utils";
import {
  API_COLLECTION_SEARCH_INDEX,
  apiCollectionCertificationTag,
  apiCollectionPageTotal,
  apiCollectionRoute,
  apiCollectionSearchFilter,
} from "./api-collection-utils";

describe("api-collection-utils", () => {
  const collection: ApiCollectionEntity = {
    certification: {
      tagLabel: {
        displayName: "Gold",
        tagFQN: "Certification.Gold",
      },
    },
    fullyQualifiedName: "orders.api.v1",
    id: "collection-1",
    name: "orders",
    service: {
      fullyQualifiedName: "catalog.api",
      type: "apiService",
    },
    tags: [
      { displayName: "Tier 1", tagFQN: "Tier.Tier1" },
      { displayName: "Public", tagFQN: "PII.Public" },
    ],
  };

  it("uses a dedicated API Collection search index and detail route", () => {
    expect(API_COLLECTION_SEARCH_INDEX).toBe("apiCollection");
    expect(apiCollectionRoute(collection)).toBe("/ontology/api-collection/orders.api.v1");
    const filter = apiCollectionSearchFilter("catalog.api", "orders");
    expect(filter.query.bool.must).toEqual(
      expect.arrayContaining([
        {
          term: {
            "service.fullyQualifiedName.keyword": "catalog.api",
          },
        },
        {
          multi_match: {
            fields: ["name", "displayName", "fullyQualifiedName"],
            query: "orders",
            type: "phrase_prefix",
          },
        },
      ])
    );
  });

  it("reads certification from the API Collection certification field", () => {
    expect(apiCollectionCertificationTag(collection)).toMatchObject({
      tagFQN: "Certification.Gold",
    });
  });

  it("adapts cursor responses to a stable table total", () => {
    expect(
      apiCollectionPageTotal(
        {
          data: [{ id: "1", name: "first" }],
          paging: { after: "next" },
        },
        2,
        10
      )
    ).toBe(21);
  });

  it("round-trips route FQNs with spaces, slashes, and Chinese characters", () => {
    const fqn = "订单服务/公开 API 中文";
    const encoded = encodeFqnRouteParam(fqn);

    expect(encoded).toContain("%2F");
    expect(decodeFqnRouteParam(encoded)).toBe(fqn);
    expect(decodeFqnRouteParam([encoded])).toBe(fqn);
  });
});
