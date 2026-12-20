import { beforeEach, describe, expect, it, vi } from "vitest";

import { search } from "@/ontology/api/om/definition/search";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  request: mocks.request,
}));

describe("search api definition", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({
      aggregations: {
        "sterms#entityType.keyword": {
          buckets: [{ doc_count: 1, key: "table" }],
        },
      },
      hits: { hits: [], total: { value: 0 } },
    });
  });

  it("queries search and normalizes aggregation keys", async () => {
    const response = await search.query({
      excludeSourceFields: ["columns", "queries"],
      index: ["table", "dashboard"],
      query: "orders",
      queryFilter: { query: { bool: { must: [] } } },
      size: 15,
      sortField: "updatedAt",
      sortOrder: "desc",
    });

    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsed = new URL(String(url), "http://localhost");

    expect(parsed.pathname).toBe("/api/v1/search/query");
    expect(parsed.searchParams.get("index")).toBe("table,dashboard");
    expect(parsed.searchParams.get("q")).toBe("orders");
    expect(parsed.searchParams.get("size")).toBe("15");

    expect(parsed.searchParams.get("sort_field")).toBe("updatedAt");
    expect(parsed.searchParams.getAll("exclude_source_fields")).toEqual(["columns", "queries"]);
    expect(response.aggregations).toEqual({
      "entityType.keyword": {
        buckets: [{ doc_count: 1, key: "table" }],
      },
    });
  });

  it("includeTopHit maps to include_top_hit (OM 2.0.7)", async () => {
    mocks.request.mockResolvedValue({ hits: { hits: [], total: { value: 0 } } });
    await search.query({ index: "dataAsset", includeTopHit: true });
    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsed = new URL(String(url), "http://localhost");
    expect(parsed.searchParams.get("include_top_hit")).toBe("true");
  });

  it("requests aggregate options with escaped wildcard value", async () => {
    await search.aggregate({
      field: "entityType.keyword",
      index: "dataAsset",
      query: { query: { bool: { must: [] } } },
      value: "table+view",
    });

    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsed = new URL(String(url), "http://localhost");

    expect(parsed.pathname).toBe("/api/v1/search/aggregate");
    expect(parsed.searchParams.get("field")).toBe("entityType.keyword");
    expect(parsed.searchParams.get("value")).toBe(".*table\\+view.*");
    expect(parsed.searchParams.get("q")).toBe(JSON.stringify({ query: { bool: { must: [] } } }));
  });

  it("uses POST body for independent aggregate mode", async () => {
    await search.aggregate({
      field: "serviceType",
      independent: true,
      index: ["table", "topic"],
      size: 20,
      value: "Mysql",
    });

    const [url, init] = mocks.request.mock.calls[0] ?? [];

    expect(url).toBe("/api/v1/search/aggregate");
    expect(init).toMatchObject({ method: "POST" });
    expect(JSON.parse(init.body)).toEqual({
      fieldName: "serviceType",
      fieldValue: ".*Mysql.*",
      index: "table,topic",
      size: 20,
    });
  });
});
