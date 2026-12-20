import { beforeEach, describe, expect, it, vi } from "vitest";

import { myData } from "@/ontology/api/om/definition/my-data";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  request: mocks.request,
}));

describe("my-data api definition", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({
      hits: { hits: [], total: { value: 0 } },
    });
  });

  it("applies the selected domain to search suggestions", async () => {
    const queryFilter = {
      query: {
        bool: {
          must: [
            {
              bool: {
                should: [
                  { term: { "domains.fullyQualifiedName": "需求计划域" } },
                  { prefix: { "domains.fullyQualifiedName": "需求计划域." } },
                ],
              },
            },
          ],
        },
      },
    };

    await myData.searchSuggestions("id", 15, queryFilter);

    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsed = new URL(String(url), "http://localhost");

    expect(parsed.pathname).toBe("/api/v1/search/query");
    expect(parsed.searchParams.get("q")).toBe("id");
    expect(parsed.searchParams.get("size")).toBe("15");
    expect(parsed.searchParams.get("deleted")).toBe("false");
    expect(parsed.searchParams.getAll("exclude_source_fields")).toEqual([
      "columns",
      "queries",
      "columnNames",
    ]);
    expect(JSON.parse(parsed.searchParams.get("query_filter") || "null")).toEqual(queryFilter);
  });
});
