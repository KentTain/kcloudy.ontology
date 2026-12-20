import { beforeEach, describe, expect, it, vi } from "vitest";

import { categories } from "@/ontology/api/om/definition/categories";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  request: mocks.request,
}));

describe("categories asset relationship API", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({});
  });

  it("removes asset relationships without deleting the assets", async () => {
    const asset = {
      fullyQualifiedName: "service.database.orders",
      id: "asset-id",
      name: "orders",
      type: "table",
    };

    await categories.removeAssetsFromTag("tag-id", [asset]);

    const [url, init] = mocks.request.mock.calls[0] ?? [];
    expect(url).toBe("/api/v1/tags/tag-id/assets/remove");
    expect(init).toMatchObject({ method: "PUT" });
    expect(JSON.parse(init.body)).toEqual({
      assets: [asset],
      dryRun: false,
    });
  });
});
