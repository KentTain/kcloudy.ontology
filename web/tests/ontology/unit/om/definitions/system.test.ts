import { beforeEach, describe, expect, it, vi } from "vitest";

import { system } from "@/ontology/api/om/definition/system";

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
}));

vi.mock("@/ontology/api/om/metadata-client", () => ({
  request: mocks.request,
}));

describe("system API definition", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue({});
  });

  it("读取用户资源限制并透传 cache 参数和中止信号", async () => {
    const controller = new AbortController();

    await system.getResourceFeatureLimit("user", { cache: true }, { signal: controller.signal });

    expect(mocks.request).toHaveBeenCalledWith("/api/v1/limits/features/user?cache=true", {
      signal: controller.signal,
    });
  });
});
