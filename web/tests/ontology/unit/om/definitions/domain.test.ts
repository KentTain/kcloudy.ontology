import { beforeEach, describe, expect, it, vi } from "vitest";

import { domain } from "@/ontology/api/om/definition/domain";

const mocks = vi.hoisted(() => ({ request: vi.fn() }));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  request: mocks.request,
}));

describe("domain API definition", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({});
  });

  it("uses encoded domain relation endpoints with the assets payload", async () => {
    const payload = {
      assets: [{ id: "table-id", type: "table" }],
    };

    await domain.addAssetsToDomain("Business.Sales / CN", payload);
    await domain.removeAssetsFromDomain("Business.Sales / CN", payload);

    expect(mocks.request.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/domains/Business.Sales%20%2F%20CN/assets/add",
      "/api/v1/domains/Business.Sales%20%2F%20CN/assets/remove",
    ]);
    for (const [, init] of mocks.request.mock.calls) {
      expect(init).toMatchObject({ method: "PUT" });
      expect(JSON.parse(init.body)).toEqual(payload);
    }
  });

  it("passes domain filters to the search query and returns its aggregations", async () => {
    const queryFilter = {
      query: {
        bool: {
          must: [{ term: { "domainType.keyword": "Aggregate" } }],
        },
      },
    };
    const aggregations = {
      "domainType.keyword": {
        buckets: [{ doc_count: 2, key: "Aggregate" }],
      },
    };
    mocks.request.mockResolvedValue({
      aggregations,
      hits: {
        hits: [{ _id: "domain-id", _source: { name: "Sales" } }],
        total: { value: 1 },
      },
    });

    const response = await domain.searchDomains({ page: 2, query: "sales", queryFilter, size: 20 });

    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsedUrl = new URL(String(url), "http://localhost");
    expect(parsedUrl.searchParams.get("query_filter")).toBe(JSON.stringify(queryFilter));
    expect(parsedUrl.searchParams.get("from")).toBe("20");
    expect(response.aggregations).toEqual(aggregations);
    expect(response.items).toEqual([{ id: "domain-id", name: "Sales" }]);
  });
});
