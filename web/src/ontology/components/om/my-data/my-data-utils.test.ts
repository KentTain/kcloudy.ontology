import { describe, expect, it } from "vitest";

import type { MetadataAsset, SearchBucket, TotalAssetsChartRawItem } from "@/ontology/api/om";
import {
  buildDomainFilter,
  buildFollowerFilter,
  buildOwnerFilter,
  combineFilters,
  escapeSearchQuery,
  getDomainFqn,
  getEntityPath,
  getExploreSearchPath,
  getExploreServiceTypePath,
  groupSearchSuggestions,
  normalizeTotalAssets,
  sortAssets,
  sortServiceBuckets,
} from "./my-data-utils";

describe("my-data-utils", () => {
  it("sorts assets by latest and names", () => {
    const assets = [
      { id: "1", name: "b", updatedAt: 1 },
      { id: "2", name: "a", updatedAt: 3 },
    ] satisfies MetadataAsset[];

    expect(sortAssets(assets, "latest").map((item) => item.id)).toEqual(["2", "1"]);
    expect(sortAssets(assets, "a-to-z").map((item) => item.name)).toEqual(["a", "b"]);
  });

  it("sorts service aggregation buckets", () => {
    const buckets = [
      { doc_count: 2, key: "mysql" },
      { doc_count: 10, key: "bigquery" },
    ] satisfies SearchBucket[];

    expect(sortServiceBuckets(buckets, "high-to-low").map((item) => item.key)).toEqual([
      "bigquery",
      "mysql",
    ]);
    expect(sortServiceBuckets(buckets, "a-to-z").map((item) => item.key)).toEqual([
      "bigquery",
      "mysql",
    ]);
  });

  it("builds domain and entity paths", () => {
    expect(buildDomainFilter("sales")?.query?.bool?.must).toEqual([
      {
        bool: {
          should: [
            { term: { "domains.fullyQualifiedName": "sales" } },
            { prefix: { "domains.fullyQualifiedName": "sales." } },
          ],
        },
      },
    ]);
    expect(getDomainFqn({ displayName: "需求计划域" })).toBe("需求计划域");
    expect(getDomainFqn({ displayName: "显示名称", fullyQualifiedName: "需求计划域" })).toBe(
      "需求计划域"
    );
    expect(getEntityPath({ entityType: "table", fullyQualifiedName: "db.schema.t" })).toBe(
      "/ontology/database-table/db.schema.t"
    );
    expect(getEntityPath({ entityType: "table", fqn: "db.schema.t" })).toBe(
      "/ontology/database-table/db.schema.t"
    );
    expect(getEntityPath({ entityType: "topic", fullyQualifiedName: "kafka.orders" })).toBe(
      "/ontology/explore?entityType=topic&search=kafka.orders"
    );
    expect(
      getEntityPath({ entityType: "topic", fullyQualifiedName: "kafka.orders" }, "sales.domain")
    ).toBe("/ontology/explore?entityType=topic&search=kafka.orders&domainFqn=sales.domain");
    expect(getExploreSearchPath("orders", "sales.domain")).toBe(
      "/ontology/explore?search=orders&domainFqn=sales.domain"
    );
    expect(getExploreServiceTypePath("BigQuery", "sales.domain")).toBe(
      "/ontology/explore?serviceType=BigQuery&domainFqn=sales.domain"
    );
  });

  it("builds the same owner and follower filters as OpenMetadata", () => {
    expect(buildOwnerFilter(["team-id", "user-id"])).toEqual({
      query: {
        bool: {
          minimum_should_match: 1,
          should: [
            { nested: { path: "owners", query: { term: { "owners.id": "team-id" } } } },
            { nested: { path: "owners", query: { term: { "owners.id": "user-id" } } } },
          ],
        },
      },
    });
    expect(buildFollowerFilter("user-id")?.query?.bool?.must).toEqual([
      { term: { followers: "user-id" } },
    ]);
    expect(
      combineFilters(buildOwnerFilter(["user-id"]), buildDomainFilter("sales"))?.query?.bool
        ?.minimum_should_match
    ).toBe(1);
  });

  it("escapes reserved search characters and groups suggestions by entity type", () => {
    expect(escapeSearchQuery('orders+(draft):"v2"')).toBe('orders\\+\\(draft\\)\\:\\"v2\\"');

    const groups = groupSearchSuggestions(
      [
        { entityType: "glossaryTerm", id: "term-1", name: "订单" },
        { entityType: "table", id: "table-1", name: "orders" },
        { entityType: "table", id: "table-2", name: "orders_archive" },
      ],
      1
    );

    expect(
      groups.map((group) => ({ items: group.items.map((item) => item.id), label: group.label }))
    ).toEqual([
      { items: ["table-1"], label: "数据表" },
      { items: ["term-1"], label: "术语" },
    ]);
  });

  it("groups total assets chart rows by day", () => {
    const rows = [
      { count: 2, day: 1, group: "table" },
      { count: 3, day: 1, group: "dashboard" },
      { count: 4, day: 2, group: "table" },
    ] satisfies TotalAssetsChartRawItem[];

    expect(normalizeTotalAssets(rows)).toMatchObject([
      { day: 1, total: 5, values: { dashboard: 3, table: 2 } },
      { day: 2, total: 4, values: { table: 4 } },
    ]);
  });
});
