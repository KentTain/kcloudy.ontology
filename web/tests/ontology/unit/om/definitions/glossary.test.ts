import { beforeEach, describe, expect, it, vi } from "vitest";

import { glossary } from "@/ontology/api/om/definition/glossary";

const mocks = vi.hoisted(() => ({ request: vi.fn() }));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  ApiError: class ApiError extends Error {
    status = 500;
  },
  request: mocks.request,
}));

describe("glossary API definition", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({ data: [], paging: {} });
  });

  it("loads details by an encoded FQN with the required fields", async () => {
    await glossary.getGlossaryTermByFqn("销售术语.客户");

    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsed = new URL(String(url), "http://localhost");
    expect(parsed.pathname).toBe(
      "/api/v1/glossaryTerms/name/%E9%94%80%E5%94%AE%E6%9C%AF%E8%AF%AD.%E5%AE%A2%E6%88%B7"
    );
    expect(parsed.searchParams.get("fields")).toContain("childrenCount");
    expect(parsed.searchParams.get("fields")).toContain("extension");
    expect(parsed.searchParams.get("fields")).toContain("synonyms");
  });

  it("loads direct children from the current term scope and cursor", async () => {
    await glossary.listGlossaryTerms({
      after: "cursor-2",
      directChildrenOf: "sales.customer",
      limit: 50,
    });

    const [url] = mocks.request.mock.calls[0] ?? [];
    const parsed = new URL(String(url), "http://localhost");
    expect(parsed.searchParams.get("directChildrenOf")).toBe("sales.customer");
    expect(parsed.searchParams.get("after")).toBe("cursor-2");
  });

  it("creates a child with both glossary and parent FQNs", async () => {
    await glossary.createGlossaryTerm({
      description: "VIP customer",
      glossary: "sales",
      name: "vip",
      parent: { fullyQualifiedName: "sales.customer" },
    });

    const [url, init] = mocks.request.mock.calls[0] ?? [];
    expect(url).toBe("/api/v1/glossaryTerms");
    expect(JSON.parse(init.body)).toMatchObject({ glossary: "sales", parent: { fullyQualifiedName: "sales.customer" } });
  });

  it("adds asset relationships to a glossary term", async () => {
    const asset = {
      fullyQualifiedName: "service.database.orders",
      id: "asset-id",
      name: "orders",
      type: "table",
    };

    await glossary.addAssetsToGlossaryTerm("term/id", [asset]);

    const [url, init] = mocks.request.mock.calls[0] ?? [];
    expect(url).toBe("/api/v1/glossaryTerms/term%2Fid/assets/add");
    expect(init).toMatchObject({ method: "PUT" });
    expect(JSON.parse(init.body)).toEqual({ assets: [asset], dryRun: false });
  });

  it("removes asset relationships from a glossary term without deleting assets", async () => {
    const asset = {
      fullyQualifiedName: "service.database.orders",
      id: "asset-id",
      name: "orders",
      type: "table",
    };

    await glossary.removeAssetsFromGlossaryTerm("term/id", [asset]);

    const [url, init] = mocks.request.mock.calls[0] ?? [];
    expect(url).toBe("/api/v1/glossaryTerms/term%2Fid/assets/remove");
    expect(init).toMatchObject({ method: "PUT" });
    expect(JSON.parse(init.body)).toEqual({ assets: [asset], dryRun: false });
  });

  it("uses recursive hard-delete semantics", async () => {
    await glossary.deleteGlossaryTerm("term-id");
    const [url, init] = mocks.request.mock.calls[0] ?? [];
    expect(url).toBe("/api/v1/glossaryTerms/term-id?hardDelete=true&recursive=true");
    expect(init).toMatchObject({ method: "DELETE" });
  });

  it("builds glossaryTerm activity links", async () => {
    await glossary.getActivityCount({ entityFqn: "sales.customer", entityType: "glossaryTerm" });
    const [url] = mocks.request.mock.calls[0] ?? [];
    expect(new URL(String(url), "http://localhost").searchParams.get("entityLink")).toBe(
      "<#E::glossaryTerm::sales.customer>"
    );
  });
});
