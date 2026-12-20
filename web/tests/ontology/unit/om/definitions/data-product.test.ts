import { beforeEach, describe, expect, it, vi } from "vitest";

import { dataProduct } from "@/ontology/api/om/definition/data-product";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  request: mocks.request,
}));

describe("data product detail API", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({
      inputPorts: { data: [], paging: { total: 0 } },
      outputPorts: { data: [], paging: { total: 0 } },
    });
  });

  it("encodes FQN and requests detail fields", async () => {
    await dataProduct.getDataProductByFqn("team.Customer 360", {
      fields: ["owners", "assets"],
    });

    const [url, init] = mocks.request.mock.calls[0] ?? [];
    const parsed = new URL(`https://example.test${url}`);
    expect(parsed.pathname).toBe("/api/v1/dataProducts/name/team.Customer%20360");
    expect(parsed.searchParams.get("fields")).toBe("owners,assets");
    expect(parsed.searchParams.get("include")).toBe("all");
    expect(init).toEqual({ signal: undefined });
  });

  it("uses data product relation endpoints with the assets payload", async () => {
    const payload = {
      assets: [{ id: "table-id", type: "table" }],
    };

    await dataProduct.addAssetsToDataProduct("team.Customer 360", payload);
    await dataProduct.removeAssetsFromDataProduct("team.Customer 360", payload);
    await dataProduct.addInputPortsToDataProduct("team.Customer 360", payload);
    await dataProduct.removeInputPortsFromDataProduct("team.Customer 360", payload);
    await dataProduct.addOutputPortsToDataProduct("team.Customer 360", payload);
    await dataProduct.removeOutputPortsFromDataProduct("team.Customer 360", payload);

    expect(mocks.request.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/dataProducts/team.Customer%20360/assets/add",
      "/api/v1/dataProducts/team.Customer%20360/assets/remove",
      "/api/v1/dataProducts/team.Customer%20360/inputPorts/add",
      "/api/v1/dataProducts/team.Customer%20360/inputPorts/remove",
      "/api/v1/dataProducts/team.Customer%20360/outputPorts/add",
      "/api/v1/dataProducts/team.Customer%20360/outputPorts/remove",
    ]);
    for (const [, init] of mocks.request.mock.calls) {
      if (init?.method === "PUT") {
        expect(JSON.parse(init.body)).toEqual(payload);
      }
    }
  });

  it("passes pagination and fields to input and output port APIs", async () => {
    await dataProduct.getDataProductInputPorts("team.Customer 360", {
      fields: "owners,tags",
      limit: 5,
      offset: 10,
    });
    await dataProduct.getDataProductOutputPorts("team.Customer 360", {
      fields: "owners,tags",
      limit: 7,
      offset: 14,
    });

    expect(mocks.request.mock.calls[0]?.[0]).toBe(
      "/api/v1/dataProducts/name/team.Customer%20360/inputPorts?fields=owners%2Ctags&limit=5&offset=10"
    );
    expect(mocks.request.mock.calls[1]?.[0]).toBe(
      "/api/v1/dataProducts/name/team.Customer%20360/outputPorts?fields=owners%2Ctags&limit=7&offset=14"
    );
  });

  it("fans the ports view out to the input/output endpoints with pagination and fields", async () => {
    const signal = new AbortController().signal;

    await dataProduct.getDataProductPortsView("team.Customer 360", {
      fields: ["owners", "tags"],
      inputLimit: 2,
      inputOffset: 4,
      outputLimit: 3,
      outputOffset: 6,
      signal,
    });

    // 后端无 portsView 聚合端点：前端按 inputPorts/outputPorts 并调聚合
    expect(mocks.request.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/dataProducts/name/team.Customer%20360/inputPorts?fields=owners%2Ctags&limit=2&offset=4",
      "/api/v1/dataProducts/name/team.Customer%20360/outputPorts?fields=owners%2Ctags&limit=3&offset=6",
    ]);
    expect(mocks.request.mock.calls[0]?.[1]).toEqual({ signal });
  });

  it("preserves the list deletion query contract", async () => {
    await dataProduct.deleteDataProduct("product id", {
      hardDelete: true,
      recursive: false,
    });

    expect(mocks.request.mock.calls[0]?.[0]).toBe(
      "/api/v1/dataProducts/product%20id?recursive=false&hardDelete=true"
    );
    expect(mocks.request.mock.calls[0]?.[1]).toEqual({ method: "DELETE" });
  });

  it("normalizes an array response from port list endpoints", async () => {
    mocks.request.mockResolvedValueOnce([{ id: "table-id", name: "orders", type: "table" }]);

    const response = await dataProduct.getDataProductInputPorts("team.Customer");

    expect(response).toEqual({
      data: [{ id: "table-id", name: "orders", type: "table" }],
      paging: { total: 1 },
    });
  });

  it("passes list filters and returns search aggregations", async () => {
    const queryFilter = {
      query: {
        bool: {
          must: [{ term: { ownerDisplayName: "Data Team" } }],
        },
      },
    };
    const aggregations = {
      ownerDisplayName: {
        buckets: [{ doc_count: 3, key: "Data Team" }],
      },
    };
    mocks.request.mockResolvedValueOnce({
      aggregations,
      hits: {
        hits: [{ _id: "product-id", _source: { name: "Customer360" } }],
        total: { value: 1 },
      },
    });

    const response = await dataProduct.listDataProducts({
      page: 2,
      query: "customer",
      queryFilter,
      size: 20,
    });

    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsedUrl = new URL(String(url), "http://localhost");
    expect(parsedUrl.searchParams.get("query_filter")).toBe(JSON.stringify(queryFilter));
    expect(parsedUrl.searchParams.get("from")).toBe("20");
    expect(response.aggregations).toEqual(aggregations);
    expect(response.items).toEqual([{ id: "product-id", name: "Customer360" }]);
  });
});
