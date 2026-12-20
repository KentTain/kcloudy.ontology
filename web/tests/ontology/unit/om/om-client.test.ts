import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  MetadataApiError,
  metadataRequest,
  metadataRequestForm,
} from "@/ontology/api/om/metadata-client";

const mocks = vi.hoisted(() => ({
  fetch: vi.fn(),
}));

describe("ontology api/om metadata client（Alon 移植适配版）", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.stubGlobal("fetch", mocks.fetch);
    localStorage.clear();
    localStorage.setItem("token", "iam-token");
    localStorage.setItem("tenant_id", "tenant-1");
    mocks.fetch.mockImplementation(
      async () => new Response(JSON.stringify({ data: { id: "asset-id" } }), { status: 200 })
    );
  });

  it("每次请求按 localStorage 注入 iam Token 与 X-Tenant-Id，基址为 /api/ontology", async () => {
    await metadataRequest("/api/v1/tables/asset-id");
    await metadataRequest("/api/v1/tables/asset-id");

    expect(mocks.fetch).toHaveBeenCalledWith(
      "/api/ontology/api/v1/tables/asset-id",
      expect.objectContaining({ headers: expect.any(Headers) })
    );
    const headers = mocks.fetch.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer iam-token");
    expect(headers.get("X-Tenant-Id")).toBe("tenant-1");
  });

  it("token 变更后下一次请求即时生效（按请求读取）", async () => {
    await metadataRequest("/api/v1/tables/a");
    localStorage.setItem("token", "iam-token-2");
    await metadataRequest("/api/v1/tables/b");

    const headers = mocks.fetch.mock.calls[1]?.[1]?.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer iam-token-2");
  });

  it("auth:false 探测请求不注入认证头", async () => {
    await metadataRequest("/api/v1/system/version", {}, { auth: false });

    const headers = mocks.fetch.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("Authorization")).toBeNull();
    expect(headers.get("X-Tenant-Id")).toBeNull();
  });

  it("401 清理 iam 会话键并抛 MetadataApiError", async () => {
    mocks.fetch.mockResolvedValue(
      new Response(JSON.stringify({ message: "unauthorized" }), { status: 401 })
    );

    await expect(metadataRequest("/api/v1/glossaries")).rejects.toBeInstanceOf(MetadataApiError);
    expect(localStorage.getItem("token")).toBeNull();
    expect(localStorage.getItem("refresh_token")).toBeNull();
    expect(localStorage.getItem("tenant_id")).toBeNull();
  });

  it("FormData 请求不覆盖浏览器生成的 Content-Type", async () => {
    await metadataRequestForm("/api/v1/glossaries/name/x/import", new FormData());

    const headers = mocks.fetch.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.has("Content-Type")).toBe(false);
  });

  it("响应三态解析：JSON 解析 / 空响应 undefined / 非 JSON 文本原文", async () => {
    await expect(metadataRequest("/api/v1/glossaries")).resolves.toEqual({
      data: { id: "asset-id" },
    });

    mocks.fetch.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(metadataRequest("/api/v1/tables/x/sampleData")).resolves.toBeUndefined();

    mocks.fetch.mockResolvedValue(new Response("turtle-text", { status: 200 }));
    await expect(metadataRequest("/api/v1/rdf/glossary/1/export")).resolves.toBe("turtle-text");
  });

  it("默认 JSON Content-Type；绝对 URL 直通", async () => {
    await metadataRequest("https://example.com/api/v1/x");

    const headers = mocks.fetch.mock.calls[0]?.[1]?.headers as Headers;
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(mocks.fetch.mock.calls[0]?.[0]).toBe("https://example.com/api/v1/x");
  });
});
